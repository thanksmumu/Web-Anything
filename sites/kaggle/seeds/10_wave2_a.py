import json
from pathlib import Path


LESSONS = {
    'intro-to-programming': ['Arithmetic and Variables', 'Functions', 'Data Types', 'Conditions and Conditional Statements', 'Intro to Lists'],
    'python': ['Hello, Python', 'Functions and Getting Help', 'Booleans and Conditionals', 'Lists', 'Loops and List Comprehensions', 'Strings and Dictionaries', 'Working with External Libraries'],
    'intro-to-machine-learning': ['How Models Work', 'Basic Data Exploration', 'Your First Machine Learning Model', 'Model Validation', 'Underfitting and Overfitting', 'Random Forests', 'Machine Learning Competitions'],
    'pandas': ['Creating, Reading and Writing', 'Indexing, Selecting & Assigning', 'Summary Functions and Maps', 'Grouping and Sorting', 'Data Types and Missing Values', 'Renaming and Combining'],
    'intermediate-machine-learning': ['Missing Values', 'Categorical Variables', 'Pipelines', 'Cross-Validation', 'XGBoost', 'Data Leakage'],
    'data-visualization': ['Hello, Seaborn', 'Line Charts', 'Bar Charts and Heatmaps', 'Scatter Plots', 'Distributions'],
    'feature-engineering': ['Mutual Information', 'Creating Features', 'Clustering With K-Means', 'Principal Component Analysis', 'Target Encoding'],
    'intro-to-sql': ['Getting Started With SQL and BigQuery', 'Select, From & Where', 'Group By, Having & Count', 'Order By', 'Joining Data'],
    'advanced-sql': ['JOINs and UNIONs', 'Analytic Functions', 'Nested and Repeated Data', 'Writing Efficient Queries'],
    'time-series': ['Linear Regression With Time Series', 'Trend', 'Seasonality', 'Time Series as Features', 'Hybrid Models'],
    'data-cleaning': ['Handling Missing Values', 'Scaling and Normalization', 'Parsing Dates', 'Character Encodings', 'Inconsistent Data Entry'],
    'intro-to-ai-ethics': ['Human-Centered Design for AI', 'Identifying Bias in AI', 'AI Fairness', 'Model Cards'],
    'geospatial-analysis': ['Your First Map', 'Coordinate Reference Systems', 'Interactive Maps', 'Manipulating Geospatial Data'],
    'machine-learning-explainability': ['Use Cases for Model Insights', 'Permutation Importance', 'Partial Plots', 'SHAP Values'],
    'intro-to-game-ai-and-reinforcement-learning': ['Play the Game', 'One-Step Lookahead', 'N-Step Lookahead', 'Deep Reinforcement Learning'],
    '5-day-agents-vibecoding': ['Agent Foundations', 'Tool Calling', 'Agent Architecture', 'Vibe Coding', 'Testing Agents'],
    '5-day-agents': ['Introduction to Agents', 'Agent Tools', 'Context Engineering', 'Agent Quality', 'Agent Deployment'],
    '5-day-genai': ['Foundational Models', 'Embeddings', 'Generative AI Agents', 'Domain-Specific Models', 'MLOps for Generative AI'],
    'kaggle-benchmarks-deep-dive': ['Benchmarks', 'Tasks', 'Leaderboards'],
    'kaggle-competitions': ['Find a Competition', 'Explore the Data', 'Submit Predictions'],
    'intro-nlp': ['Text Preprocessing', 'Tokenization', 'Text Classification'],
    'intermediate-nlp': ['Word Embeddings', 'Attention', 'Transformers'],
    'advanced-nlp': ['Language Models', 'Fine-Tuning', 'Model Evaluation'],
    'model-evaluation': ['Validation Sets', 'Classification Metrics', 'Cross-Validation'],
}


PRACTICE = {
    'intro-to-programming': [
        'A variable stores a value under a name. Convert 4 hours to seconds by multiplying by 60 twice.',
        'A function uses parameters to accept different inputs. Write a function that takes a bill and a tip rate and returns the total.',
        'A string holds text, an integer holds a whole number, and a float can represent a fraction. Convert the string "12" into a number before adding 3.',
        'An if statement runs a block only when its test is true. Write a condition that gives free delivery on orders of at least $50.',
        'Python lists are ordered and start at index 0. Create a list of three temperatures and retrieve the final temperature using a negative index.'],
    'python': [
        'Python can be used as a calculator. Try changing the diameter of a circle. How does doubling its diameter affect its area?',
        'Use help(round) to inspect the arguments a function accepts. Write a function that rounds a price to two decimal places.',
        'A Boolean expression evaluates to True or False. Combine two comparisons with and to test whether a score is between 0 and 100.',
        'Use a slice to select a range of elements. For the list [2, 4, 6, 8], compare the results of [1:3] and [1:].',
        'A list comprehension transforms items while optionally filtering them. Generate the squares of even integers from 1 to 10.',
        'Dictionary keys are unique. Split a sentence into words and count occurrences of each word using a dictionary.',
        'An import gives you access to functions defined in a module. Import math and use math.sqrt to find the length of the diagonal of a 3 by 4 rectangle.'],
    'intro-to-machine-learning': [
        'A decision tree partitions training examples using a succession of questions. Sketch a tree that predicts a house price from its size and number of bedrooms.',
        'Use describe() to summarize numeric columns. Compare the minimum, median and maximum home prices and check for outliers.',
        'Choose a target and input features. Fit a DecisionTreeRegressor on housing data, then predict prices for the first five houses.',
        'Evaluate on examples the model did not see during training. Calculate the mean absolute error for predictions [3, 5] and actual values [4, 8].',
        'An overly deep tree can memorize noise. Compare validation errors for trees with 5, 50 and 500 leaf nodes.',
        'A random forest averages predictions from many trees. Compare its mean absolute error against a single decision tree using the same validation split.',
        'Train on labeled rows and predict for the test set. Save the IDs and predictions in the order specified by the sample submission.'],
    'pandas': [
        'A DataFrame is a table with labeled rows and columns. Create a table with columns Apples and Bananas and two rows of fruit sales.',
        'Use iloc for positions and loc for labels. Select the first three rows, then assign a new column to the result.',
        'Use mean() to summarize a numeric column. Subtract this value from each element to center the column around zero.',
        'Group sales by store, sum each group, then sort the totals in descending order. Which store has the highest total?',
        'Use isna() to find missing entries. Count missing values in each column and fill a missing city with Unknown.',
        'Rename a column and combine two tables with concat. Check that both tables use the same column labels first.'],
    'intermediate-machine-learning': ['Compare dropping incomplete columns with median imputation.', 'Encode a city column using one binary column per city.', 'Chain imputation, encoding and model fitting in a single pipeline.', 'Split data into five folds and average the five validation scores.', 'Compare early stopping with a fixed number of boosting rounds.', 'Remove features that would only be available after the prediction date.'],
    'data-visualization': ['Load a table and set a Seaborn theme.', 'Plot monthly sales against time and locate the largest change.', 'Compare a bar chart of total sales with a heatmap by month and store.', 'Plot price against area and color points by neighborhood.', 'Compare histograms of the same data using two bin widths.'],
    'feature-engineering': ['Rank candidate features by their mutual information with the target.', 'Build a price-per-unit feature from price and quantity.', 'Group coordinates into five clusters and inspect the cluster centers.', 'Standardize the features before computing two principal components.', 'Encode categories using only target values from the training fold.'],
    'intro-to-sql': ['Inspect a table schema and identify its primary key.', 'Select city names from a table where population exceeds one million.', 'Count orders per customer and keep customers with at least five orders.', 'Sort products by price from highest to lowest.', 'Join customers and orders using their shared customer ID.'],
    'advanced-sql': ['Compare the rows returned by an inner join and a left join.', 'Use a window function to rank products within each department.', 'Flatten an array of order items using UNNEST.', 'Reduce bytes scanned by selecting only the columns needed.'],
    'time-series': ['Fit a linear trend using the time index as a feature.', 'Smooth daily fluctuations with a seven-day moving average.', 'Group observations by weekday to identify recurring patterns.', 'Construct a one-day lag without using future values.', 'Fit a second model to the residuals of a trend model.'],
    'data-cleaning': ['Calculate the percentage of values missing from each column.', 'Compare rescaling to the unit interval with normalization.', 'Parse dates with an explicit day and month order.', 'Inspect the encoding of a file before reading it.', 'Trim whitespace and standardize capitalization in city names.'],
    'intro-to-ai-ethics': ['List people who could be affected by a loan decision model.', 'Compare the training distribution with the deployment population.', 'Compare false positive rates across groups.', 'Document intended uses, evaluation results and limitations.'],
    'geospatial-analysis': ['Plot a set of points on a city map.', 'Choose a projected coordinate system before measuring distance.', 'Add a tooltip to each marker on an interactive map.', 'Find the points contained within a neighborhood polygon.'],
    'machine-learning-explainability': ['Identify a prediction that needs an explanation.', 'Shuffle one column and measure the change in accuracy.', 'Plot the average prediction as one feature varies.', 'Identify the features contributing most to an individual prediction.'],
    'intro-to-game-ai-and-reinforcement-learning': ['List legal moves in the current board state.', 'Score each possible move by its immediate reward.', 'Compare a two-turn search with a greedy move.', 'Define the state, action space and reward for an agent.'],
    '5-day-agents-vibecoding': ['Define an agent goal and a stopping rule.', 'Describe the inputs and result of a weather tool.', 'Separate planning, action and observation in a task.', 'Write a specification for a small task planner.', 'Create an evaluation case for a failed tool call.'],
    '5-day-agents': ['Compare an agent loop with a single model call.', 'Design a tool that looks up a product by ID.', 'Select the context needed to answer a follow-up question.', 'Score an agent trace against an expected outcome.', 'Choose metrics to monitor after deployment.'],
    '5-day-genai': ['Compare two prompts that ask for the same summary.', 'Rank three documents by similarity to a query.', 'Break a research question into retrieval and synthesis steps.', 'Build an evaluation set with domain-specific terminology.', 'Track model and prompt versions for a reproducible evaluation.'],
    'kaggle-benchmarks-deep-dive': ['Write down a capability to measure.', 'Specify an input and grading rule for a single task.', 'Compare results across models on the same benchmark.'],
    'kaggle-competitions': ['Choose a competition and read its evaluation metric.', 'Identify the target column and the sample submission format.', 'Check that the prediction file has a row for each test ID.'],
    'intro-nlp': ['Normalize the case of a paragraph and remove punctuation.', 'Split a sentence into tokens and count them.', 'Choose labels for a collection of short customer reviews.'],
    'intermediate-nlp': ['Compare the nearest neighbors of two word vectors.', 'Identify which words resolve a pronoun in a sentence.', 'Describe how a positional encoding preserves word order.'],
    'advanced-nlp': ['Compare next-token predictions for two related contexts.', 'Separate training examples from held-out instructions.', 'Choose an evaluation metric for a summarization task.'],
    'model-evaluation': ['Reserve a validation set before selecting hyperparameters.', 'Use a confusion matrix to calculate precision and recall.', 'Calculate the average and spread of scores across folds.'],
}


def apply_seed(conn):
    resources = json.loads((Path(__file__).parents[1] / 'static/wave2_a/competition-content.json').read_text())
    resources.update(json.loads((Path(__file__).parents[1] / 'static/wave2_a/competition-metadata.json').read_text()))
    for key in ('references', 'segment-order', 'segment-cards'):
        resources[key] = json.loads((Path(__file__).parents[1] / 'static/wave2_a' / (key+'.json')).read_text())
    conn.execute('CREATE TABLE IF NOT EXISTS wc_orgs(slug TEXT PRIMARY KEY, title TEXT, info TEXT)')
    conn.execute('CREATE TABLE IF NOT EXISTS wc_cards(id INTEGER PRIMARY KEY, source TEXT, section TEXT, href TEXT, title TEXT, info TEXT, votes INTEGER, voted INTEGER DEFAULT 0, UNIQUE(source,section,href))')
    for slug,host in resources.pop('competition_hosts').items():
        cards=host.pop('cards')
        conn.execute('INSERT OR IGNORE INTO wc_orgs VALUES(?,?,?)',(slug,host['title'],json.dumps(host)))
        for card in cards:
            card['icon']=host['logo']
            conn.execute('INSERT OR IGNORE INTO wc_cards(source,section,href,title,info,votes) VALUES(?,?,?,?,?,0)',
                         (slug,host['tabs'][1],card['href'],card['title'],json.dumps(card)))
    conn.execute('CREATE TABLE IF NOT EXISTS competition_notebook_votes(href TEXT PRIMARY KEY)')
    public_details = json.loads((Path(__file__).parents[1] / 'static/wave2_a/public-details.json').read_text())
    topic=public_details.pop('host_topic')
    resources.update(public_details)
    resources.update(json.loads((Path(__file__).parents[1] / 'static/wave2_a/public-rankings.json').read_text()))
    resources.update(json.loads((Path(__file__).parents[1] / 'static/wave2_a/route-supplements.json').read_text()))
    activity = json.loads((Path(__file__).parents[1] / 'static/wave2_a/competition-activity.json').read_text())
    resources['/competitions/hack-ieee-ml-challenge/data']['html'] = activity['ieee']
    illustrations = [('“Submit Predictions” button', 'add45445b41da2d1d0e371ab.png', 249),
                     ('10 submissions a day.', 'd4233bf5b3b155748f542d19.png', 466)]
    for path in ('/competitions/titanic/overview', '/competitions/titanic/overview/evaluation',
                 '/competitions/titanic/overview/description'):
        if path not in resources:
            continue
        sections = resources[path]['sections']
        for caption, filename, height in illustrations:
            image = f'<img src="/static/wave2_a/{filename}" width="699" height="{height}" alt="">'
            sections[0] = sections[0].replace(caption+'<br></br>', caption+'<br>'+image)
    conn.execute('CREATE TABLE IF NOT EXISTS ca_profile_follows(handle TEXT PRIMARY KEY)')
    conn.execute('''CREATE TABLE IF NOT EXISTS wb_topics(href TEXT PRIMARY KEY, parent TEXT, title TEXT,
                 author TEXT, age TEXT, body TEXT, icon TEXT, votes INTEGER, voted INTEGER DEFAULT 0, reacted INTEGER DEFAULT 0)''')
    conn.execute('INSERT OR IGNORE INTO wb_topics VALUES(:href,:parent,:title,:author,:age,:body,:icon,:votes,0,0)',topic)
    conn.execute('UPDATE wb_topics SET votes=:votes WHERE href=:href AND votes=0',topic)
    arena = [('poker-heads-up','Heads Up Poker',1), ('chess-suite','Chess Suite',2),
             ('werewolf','Werewolf',1), ('go','Go',1), ('checkers','Checkers',1)]
    for position,(slug,title,version) in enumerate(arena,1):
        href=f'/benchmarks/kaggle/{slug}/versions/{version}'
        if slug=='chess-suite':
            info=['Kaggle Game Arena benchmark designed to evaluate and compare the strategic reasoning of today’s LLMs','Kaggle','#1','Gemini 3.5 Flash','1358']
            footer=[]
        else:
            game=resources['games'][slug]
            info=[game[4],game[2],'#1',game[5],game[7],game[8]]
            footer=['Updated',game[3]]
        payload=dict(info=info,footer=footer,pics=[],icon='/static/wave2_c/4a33de94ebe2be6862073d00.svg')
        conn.execute("INSERT OR IGNORE INTO wc_cards(id,source,section,href,title,info,votes) VALUES(?,'benchmarks','Game Arena',?,?,?,0)",
                     (position-100,href,title,json.dumps(payload)))
    conn.execute('CREATE TABLE IF NOT EXISTS competition_reactions(path TEXT PRIMARY KEY, choice INTEGER NOT NULL)')
    conn.execute('CREATE TABLE IF NOT EXISTS competition_resources(path TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    conn.execute('CREATE TABLE IF NOT EXISTS competition_comment_votes(path TEXT, position INTEGER, PRIMARY KEY(path,position))')
    conn.executemany('INSERT OR IGNORE INTO competition_resources VALUES(?,?)',
                     [(path, json.dumps(content)) for path,content in resources.items()])
    conn.execute('''CREATE TABLE IF NOT EXISTS wb_catalog(href TEXT PRIMARY KEY, kind TEXT, title TEXT,
                 section TEXT, details TEXT, votes INTEGER DEFAULT 0, voted INTEGER DEFAULT 0,
                 joined INTEGER DEFAULT 0, created INTEGER DEFAULT 0)''')
    pins = json.loads((Path(__file__).parents[1] / 'static/wave2_a/pinned-work.json').read_text())
    conn.execute('CREATE TABLE IF NOT EXISTS profile_pins(handle TEXT, href TEXT, position INTEGER, medal TEXT, PRIMARY KEY(handle,href))')
    conn.execute('CREATE TABLE IF NOT EXISTS profile_bios(handle TEXT PRIMARY KEY, bio TEXT NOT NULL)')
    conn.execute('INSERT OR IGNORE INTO profile_bios VALUES(?,?)', ('sarveshchhetri',pins['bio']))
    for position, pin in enumerate(pins['datasets']):
        conn.execute("""INSERT OR IGNORE INTO wb_catalog(href,kind,title,section,details,votes)
                        VALUES(?,'datasets',?,'Results',?,?)""",
                     (pin['href'],pin['title'],json.dumps(pin['details']),pin['votes']))
        conn.execute('INSERT OR IGNORE INTO profile_pins VALUES(?,?,?,?)',
                     ('sarveshchhetri',pin['href'],position,pin['medal']))
    for entry in activity['topics']:
        if entry['missing_parent']:
            conn.execute("INSERT OR IGNORE INTO wb_catalog(href,kind,title,section,details) VALUES(?,'competitions',?,'Discussion',?)",
                         (entry['parent'],entry['competition'],json.dumps({'sections':[], 'tags':[]})))
        conn.execute("""INSERT OR IGNORE INTO wb_topics(href,parent,title,author,age,body,icon,votes)
                        VALUES(:href,:parent,:title,:author,:age,'','',0)""",entry)
    for dataset in resources['play']:
        details = dict(dataset, owner='Kaggle', usability='8.1', time='3 days ago')
        conn.execute("INSERT OR IGNORE INTO wb_catalog(href,kind,title,section,details) VALUES(?,'datasets',?,'Results',?)",
                     (dataset['href'], dataset['title'], json.dumps(details)))
    catalog = json.loads((Path(__file__).parents[1] / 'static/wave2_a/catalog.json').read_text())
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS code_sections(name TEXT PRIMARY KEY, label TEXT);
        CREATE TABLE IF NOT EXISTS code_books(
            path TEXT PRIMARY KEY, title TEXT, author TEXT, category TEXT, meta TEXT,
            votes INTEGER DEFAULT 0, voted INTEGER DEFAULT 0, saved INTEGER DEFAULT 0,
            viewed INTEGER DEFAULT 0, version INTEGER DEFAULT 0, cells TEXT, parent TEXT);
        CREATE TABLE IF NOT EXISTS code_versions(path TEXT, version INTEGER, title TEXT,
            cells TEXT, note TEXT, PRIMARY KEY(path,version));
        CREATE TABLE IF NOT EXISTS code_comments(id INTEGER PRIMARY KEY, path TEXT, body TEXT);
        CREATE TABLE IF NOT EXISTS learn_courses(path TEXT PRIMARY KEY, title TEXT,
            description TEXT, image TEXT, started INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS learn_lessons(course TEXT, position INTEGER, title TEXT, practice TEXT,
            done INTEGER DEFAULT 0, PRIMARY KEY(course,position));
        CREATE TABLE IF NOT EXISTS learn_views(section TEXT PRIMARY KEY, layout TEXT);
    ''')
    conn.execute('CREATE TABLE IF NOT EXISTS course_reading(course TEXT PRIMARY KEY, tutorial INTEGER NOT NULL)')
    conn.execute("INSERT OR IGNORE INTO course_reading VALUES('/learn/python',1)")
    conn.executemany('INSERT OR IGNORE INTO code_sections VALUES(?,?)', catalog['groups'])
    conn.executemany('INSERT OR IGNORE INTO learn_views VALUES(?,?)', [('Guides','grid'), ('Courses','list')])
    for book in catalog['books']:
        path, title = book.pop('path'), book.pop('title')
        version = book.pop('version', 1)
        source = book.get('competition') or book.get('subtitle') or title
        sample = 'import pandas as pd\nimport os\n\nfor root, folders, files in os.walk("/kaggle/input"):\n    print(files)'
        if 'titanic-tutorial' in path:
            sample = 'import pandas as pd\ntrain_data = pd.read_csv("/kaggle/input/titanic/train.csv")\ntrain_data.head()'
        if 'python-data-visualizations' in path:
            sample = 'import pandas as pd\nimport seaborn as sns\niris = pd.read_csv("/kaggle/input/iris/Iris.csv")\niris.head()'
        cells = json.dumps([dict(kind='markdown', text=source), dict(kind='code', text=sample)])
        conn.execute('''INSERT OR IGNORE INTO code_books(path,title,author,category,meta,votes,version,cells)
                        VALUES(?,?,?,?,?,?,?,?)''', (path,title,book.pop('author'),book.pop('category'),
                        json.dumps(book),book['votes'],version,cells))
        conn.execute('INSERT OR IGNORE INTO code_versions VALUES(?,?,?,?,?)', (path,version,title,cells,''))
    for path, title, description, image in catalog['learn']:
        conn.execute('INSERT OR IGNORE INTO learn_courses(path,title,description,image) VALUES(?,?,?,?)',
                     (path,title,description,image))
        slug = path.split('/')[-1]
        for index, lesson in enumerate(LESSONS[slug], 1):
            conn.execute('INSERT OR IGNORE INTO learn_lessons(course,position,title,practice) VALUES(?,?,?,?)',
                         (path,index,lesson,PRACTICE[slug][index-1]))
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name='home_catalog'").fetchone():
        for table in ['code_books', 'learn_courses']:
            conn.execute(f'INSERT OR IGNORE INTO home_catalog(href,title) SELECT path,title FROM {table}')
