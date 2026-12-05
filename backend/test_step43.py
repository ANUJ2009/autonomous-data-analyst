from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pandas as pd

ROOT = Path(tempfile.mkdtemp(prefix='step43-provenance-'))
os.chdir(ROOT)

from app.services.analysis_service import run_full_analysis
from app.provenance.lineage import load_run_provenance


def main():
    df = pd.DataFrame({
        'order_id': [1, 2, 3, 4],
        'order_date': ['2026-01-01', '2026-01-02', '2026-02-01', '2026-02-02'],
        'product': ['Phone', 'Laptop', 'Phone', 'Laptop'],
        'revenue': [100, 200, 150, 250],
        'cost': [60, 120, 90, 150],
        'quantity': [1, 2, 1, 2],
    })
    result = run_full_analysis(df, run_id='step43test', filename='sales.csv')
    provenance = load_run_provenance('step43test')
    assert result['provenance']['lineage_id'] == provenance['lineage_id']
    assert provenance['dataset']['rows'] == 4
    assert provenance['dataset']['columns'] == 6
    assert len(provenance['dataset']['schema_fingerprint']) == 64
    assert len(provenance['dataset']['content_fingerprint']) == 64
    assert provenance['audit']['secrets_stored'] is False
    assert provenance['audit']['reproducible_input_snapshot'] is True
    assert (ROOT / 'output/runs/step43test/provenance.json').exists()
    print('=== STEP 43 DATA LINEAGE & PROVENANCE TEST: PASS ===')
    print('Origin:', provenance['origin'])
    print('Lineage:', provenance['lineage_id'])
    print('Rows/Columns:', provenance['dataset']['rows'], provenance['dataset']['columns'])
    print('Secrets stored:', provenance['audit']['secrets_stored'])


if __name__ == '__main__':
    main()
