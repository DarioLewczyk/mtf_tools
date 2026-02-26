# Imports: {{{  
from pathlib import Path
import pandas as pd

#}}}
# CANONICAL_KEYS: {{{ 
CANONICAL_KEYS = {
    "time_min",
    "tc_c",
    "tc_d",
    "delta_c_d",
    "voltage",
    "setpoint",
    "delta_c_sp",
    "delta_d_sp",
    "kp",
    "ki",
    "kd",
    "timestamp",
}

#}}}
# COLUMN_ALIASES: {{{ 
COLUMN_ALIASES = {
    "timestamp": [
        "timestamp",
    ],
    "time_min":[
        'time_min',
    ],
    "tc_c":[
        'tc_c_degc',
    ],
    "tc_d":[
        'tc_d_degc',
    ],
    "delta_c_d":[
        'delta_t_c_minus_d_degc',
        'delta_c_d_degc',
    ],
    "voltage":[
        'voltage',
        'voltage_v',
    ],
    "setpoint":[
        'setpoint_degc',
    ],
    "delta_c_sp":[
        'delta_t_c_minus_sp_degc', 
        'delta_c_sp_degc', 
    ],
    "delta_d_sp":[
        'delta_d_sp_degc',
    ],
    "kp":[
        'kp',
    ],
    "ki":[
        'ki',
    ],
    "kd":[
        'kd',
    ],
}
#}}}
# ALIAS_LOOKUP: {{{ 
ALIAS_LOOKUP = {}
for canonical, aliases in COLUMN_ALIASES.items():
    for a in aliases:
        ALIAS_LOOKUP[a.lower()] = canonical
#}}}
# parse_temp_log: {{{ 
def parse_temp_log(path: Path):
    """
    Parse a temperature log CSV of any version.
    Returns a dict with canonical keys + any new columns.
    """

    if not path.exists():
        raise FileNotFoundError(f"CSV does not exist: {path}")

    df = pd.read_csv(path)

    # Normalize column names
    df.columns = [c.lower().strip() for c in df.columns]

    parsed = {}

    for col in df.columns:
        if col in ALIAS_LOOKUP:
            canonical = ALIAS_LOOKUP[col]
            parsed[canonical] = df[col].values
        else:
            # Unknown column → treat as new quantity
            parsed[col] = df[col].values

    # Add metadata
    parsed["filename"] = path.name
    parsed["path"] = str(path)

    return parsed

#}}}
# validate_parsed_log: {{{ 
REQUIRED_KEYS = [
    "time_min",
    "tc_c",
    "tc_d",
    "delta_c_d",
    "voltage",
    "setpoint",
    "delta_c_sp", 
    "kp",
    "ki",
    "kd",
]


def validate_parsed_log(parsed: dict):
    missing = [k for k in REQUIRED_KEYS if k not in parsed]
    if missing:
        raise ValueError(f"Missing required quantities: {missing}")

    # Optional: check length consistency
    lengths = {len(v) for k, v in parsed.items() if isinstance(v, (list, tuple, pd.Series, pd.Index))}

    if len(lengths) > 1:
        raise ValueError("Inconsistent column lengths in CSV")

    return True

#}}}
# load_all_temp_logs: {{{ 
def load_all_temp_logs(directory: Path):
    """
    Load and validate all temperature logs in a directory.
    Returns a dict:
        {
            0: { ... parsed log ... },
            1: { ... parsed log ... },
            ...
        }
    """

    directory = Path(directory)
    if not directory.exists():
        raise FileNotFoundError(f"Directory does not exist: {directory}")

    master = {}
    idx = 0

    for path in sorted(directory.glob("*.csv")):
        try:
            parsed = parse_temp_log(path)
            validate_parsed_log(parsed)
            master[idx] = parsed
            idx += 1
        except Exception as e:
            print(f"[WARN] Skipping {path.name}: {e}")

    return master

#}}}
