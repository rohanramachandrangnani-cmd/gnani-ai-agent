import pandas as pd
import numpy as np
from fuzzywuzzy import fuzz
import database as db

class TransformationLearner:
    """
    Reverse-engineers the transformation logic between an input file and a manually processed output file.
    Suggests rules and saves them to the rule engine for future automation.
    """
    
    def __init__(self, client_name):
        self.client_name = client_name
        self.assumptions = []

    def log_assumption(self, msg):
        self.assumptions.append(msg)

    def learn_mappings_and_rules(self, raw_df: pd.DataFrame, processed_df: pd.DataFrame):
        """
        Analyze input vs output to deduce column mappings and transformations.
        Returns a summary dictionary of what was learned.
        """
        learned_state = {
            "mapped_columns": {},
            "dropped_columns": [],
            "row_filters": [],
            "transformations": {}
        }
        
        raw_cols = raw_df.columns.tolist()
        proc_cols = processed_df.columns.tolist()

        self.log_assumption(f"Detected {len(raw_cols)} input columns and {len(proc_cols)} output columns.")
        
        # 1. Learn Column Mappings
        # We try to match output columns to input columns by overlapping data values.
        # This is more robust than just checking headers, but we'll use headers + data.
        
        for p_col in proc_cols:
            best_match = None
            best_score = 0
            
            p_sample = processed_df[p_col].dropna().astype(str).tolist()
            if not p_sample:
                continue
                
            for r_col in raw_cols:
                r_sample = raw_df[r_col].dropna().astype(str).tolist()
                if not r_sample:
                    continue
                
                # Check data overlap
                overlap_count = len(set(p_sample).intersection(set(r_sample)))
                overlap_ratio = overlap_count / len(p_sample) if len(p_sample) > 0 else 0
                
                # Check header similarity
                header_score = fuzz.ratio(p_col.lower(), r_col.lower()) / 100.0
                
                # Combined logic
                total_score = (overlap_ratio * 0.7) + (header_score * 0.3)
                
                if total_score > best_score:
                    best_score = total_score
                    best_match = r_col
                    
            if best_score > 0.4 and best_match:
                learned_state['mapped_columns'][best_match] = p_col
                self.log_assumption(f"Mapped raw column '{best_match}' to target '{p_col}' (confidence: {best_score:.2f})")
                # Save to database
                db.save_mapping(self.client_name, best_match, p_col)
                
        # 2. Identify Dropped Columns
        mapped_raws = list(learned_state['mapped_columns'].keys())
        dropped = [c for c in raw_cols if c not in mapped_raws]
        learned_state['dropped_columns'] = dropped
        if dropped:
            self.log_assumption(f"Assumed {len(dropped)} columns were intentionally excluded/dropped.")

        # 3. Detect Row Deduplication / Filtering
        if len(processed_df) < len(raw_df):
            self.log_assumption(f"Row count dropped from {len(raw_df)} to {len(processed_df)}. Looking for filtering rules...")
            
            # Simple check: are there NaNs in target columns in the raw data that were dropped?
            for r_col, p_col in learned_state['mapped_columns'].items():
                raw_nans = raw_df[r_col].isna().sum()
                proc_nans = processed_df[p_col].isna().sum()
                if raw_nans > 0 and proc_nans == 0:
                    self.log_assumption(f"Assumed filter rule: Drop rows where '{p_col}' (from '{r_col}') is missing.")
                    learned_state['row_filters'].append({"col": r_col, "rule": "drop_nan"})

        # 4. Infer Data Transformations (e.g. Phone normalization, Date formatting)
        for r_col, p_col in learned_state['mapped_columns'].items():
            r_sample = raw_df[r_col].dropna().astype(str).tolist()
            p_sample = processed_df[p_col].dropna().astype(str).tolist()
            
            if not r_sample or not p_sample:
                continue
                
            # Date formatting inference
            if ("date" in p_col.lower() or "timestamp" in p_col.lower()):
                # We assume output date format might be standardized
                self.log_assumption(f"Detected Date formatting applied to '{p_col}'. Pattern assumption: standard dd/mm/yyyy conversion.")
                learned_state['transformations'][p_col] = "format_date"
                
            # Phone number assumption
            elif ("phone" in p_col.lower() or "mobile" in p_col.lower()):
                avg_len_raw = np.mean([len(str(x)) for x in r_sample]) if r_sample else 0
                avg_len_proc = np.mean([len(str(x)) for x in p_sample]) if p_sample else 0
                if avg_len_raw > avg_len_proc and avg_len_proc <= 10.5:
                    self.log_assumption(f"Detected Phone formatting on '{p_col}'. Assumed logic: Strip country code & non-digits to 10 digits.")
                    learned_state['transformations'][p_col] = "format_phone"

        return learned_state, self.assumptions
