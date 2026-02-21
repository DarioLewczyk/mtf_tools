# Imports: {{{  
from pathlib import Path
import pandas as pd
#}}}
def ensure_pid_csv(path: Path):
    """
    Ensure the PID CSV exists and has the correct header.
    """
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, 'w') as f:
            f.write("SP\tP\tI\tD\n")


def append_pid_row(path: Path, sp, p, i, d):
    """
    Insert or update a PID calibration row for a given SP.
    If SP already exists, overwrite its P/I/D values.
    Otherwise append a new row.
    Always keep the file sorted ascending by SP.
    """

    ensure_pid_csv(path)

    # Load existing data
    df = pd.read_csv(path, delimiter='\t')

    # Normalize to lowercase internally
    df.columns = [c.lower() for c in df.columns]

    # Overwrite or append
    if (df['sp'] == sp).any():
        df.loc[df['sp'] == sp, ['p', 'i', 'd']] = [p, i, d]
    else:
        df = pd.concat([
            df,
            pd.DataFrame({'sp': [sp], 'p': [p], 'i': [i], 'd': [d]})
        ], ignore_index=True)

    # Sort
    df = df.sort_values(by='sp').reset_index(drop=True)

    # Capitalize for saving
    df.columns = [c.upper() for c in df.columns]

    # Save
    df.to_csv(path, sep='\t', index=False)

    return df

def write_pid_df(df: pd.DataFrame, path: Path):
    """
    Write a PID calibration DataFrame to disk with:
    - uppercase column names
    - tab delimiter
    - sorted ascending by SP
    - no index column
    """

    # Normalize column names to uppercase
    df.columns = [c.upper() for c in df.columns]

    # Ensure required columns exist
    required = {'SP', 'P', 'I', 'D'}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    # Sort
    df = df.sort_values(by='SP').reset_index(drop=True)

    # Save
    df.to_csv(path, sep='\t', index=False)

    return df

