import json


def apply_seed(conn):
    path = '/datasets/demo_kaggler/wv2-datasets-sample'
    details = {
        'owner': 'Jordan Chen', 'byline': 'Jordan Chen', 'meta': 'Private',
        'description': 'Monthly adoption and foster placements by shelter. Each row counts animals entering care and placements completed during the month.',
        'filename': 'shelter_outcomes.csv', 'usability': '7.50',
        'tags': ['Animals', 'Tabular'], 'time': '2 days ago',
        'preview': [
            ['month', 'shelter', 'intake', 'adopted', 'fostered'],
            ['2026-09', 'West Park', 54, 39, 8], ['2026-09', 'Hillcrest', 46, 33, 9],
            ['2026-10', 'West Park', 51, 41, 6], ['2026-10', 'Hillcrest', 49, 40, 7],
            ['2026-11', 'West Park', 63, 48, 10], ['2026-11', 'Hillcrest', 53, 42, 6],
        ]
    }
    conn.execute('INSERT OR IGNORE INTO wb_catalog(href,kind,title,section,details,created) VALUES(?,?,?,?,?,1)',
                 (path, 'datasets', 'Monthly Shelter Outcomes', 'Results', json.dumps(details)))
    conn.execute('INSERT OR IGNORE INTO wb_comments(parent,author,body) VALUES(?,?,?)',
                 (path + '/suggestions', 'Jordan Chen', 'Document whether an animal fostered and adopted in the same month appears in both placement counts.'))
