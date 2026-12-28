"""Restore legacy Edge inputs in memory only. Never change the chapter scripts."""
import csv
import json
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent


@lru_cache(maxsize=1)
def _readings():
    index = {}
    with (HERE / 'readings.csv').open(encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f):
            key = row['scene'], row['id'], row['text']
            if key in index:
                raise ValueError(f'Duplicate archived reading: {key[:2]}')
            index[key] = row['edge']
    return index


def edge_script(scene):
    """Only apply the archived reading if the scene, line ID and entire text still match."""
    lines = json.loads((HERE.parent / scene / 'script.json').read_text('utf8'))
    source = 'ch37' if scene == 'ch37v' else scene
    readings = _readings()
    for line in lines:
        key = source, line['id'], line['text']
        if 'silent' not in line and key in readings:
            line['edge'] = readings[key]
    return lines
