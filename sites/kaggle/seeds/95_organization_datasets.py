import json


def apply_seed(conn):
    records = [
        ('automobile-market-analytics-dataset', 'Automobile Market Analytics Dataset', 45, {
            'description': 'A synthetic automobile dataset containing vehicle specifications, ownership history, maintenance records, and selling prices for machine learning, automotive analytics, and predictive modeling.',
            'meta': '5,500 vehicle records', 'time': '5 months ago', 'license': 'MIT', 'usability': '10.00',
            'preview': [['Feature', 'Description'], ['Make', 'Vehicle manufacturer (Toyota, Honda, BMW, Mercedes-Benz, Audi, etc.)'], ['Model', 'Vehicle model']],
            'readme': [['h2', 'Automobile Market Analytics Dataset: Vehicle Specifications, History & Pricing'], ['p', 'The Automobile Market Analytics Dataset is a synthetic dataset designed to simulate realistic used car listings. It contains 5,500 vehicle records with detailed information about automobile specifications, ownership history, maintenance records, geographical location, and estimated selling prices.']]
        }),
        ('superimagenet', 'Super Image Net', 14, {
            'description': 'ImageNet-100 + ImageNet-Tiny, for Image Classification',
            'meta': 'ImageNet-100 + ImageNet-Tiny', 'time': 'a year ago', 'license': 'MIT', 'usability': '7.50',
            'preview': [['Feature', 'ImageNet-100', 'TinyImageNet'], ['Classes', '100 (First 100 WNIDs)', '200 (First 200 WNIDs)'], ['Resolution', '224 x 224 pixels', '64 x 64 pixels'], ['Primary Use', 'Scaling laws & Innovation', 'TinyML & Edge AI'], ['Input Channels', '3 (RGB)', '3 (RGB)']],
            'readme': [['h2', 'Dataset Overview'], ['p', 'This dataset contains two standardized subsets of the ILSVRC 2012 (ImageNet) object localization challenge. It is specifically curated for benchmarking high-efficiency neural architectures, such as Mixture-of-Experts (MoE) and Vision Transformers (ViTs), with a focus on models under 10M parameters.']]
        })
    ]
    for slug, title, votes, details in records:
        href = '/datasets/ieee-cs-nirma/' + slug
        details.update(owner='IEEE Computer Society Nirma', title=title, href=href)
        conn.execute('INSERT OR IGNORE INTO wb_catalog (href,kind,title,section,details,votes) VALUES (?,?,?,?,?,?)',
                     (href, 'datasets', title, 'IEEE Computer Society Nirma', json.dumps(details), votes))
