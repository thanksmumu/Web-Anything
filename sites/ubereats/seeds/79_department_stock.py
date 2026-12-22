import re
from uuid import NAMESPACE_URL, uuid5


def apply_seed(conn):
    patterns = {
        'Accessories': 'airtag|earbuds|apple watch|charging cable',
        'Alcohol': 'champagne wine|winter wine|domestic wine|pinot noir|750ml gift set',
        'Baking Essentials': 'betty crocker|baking mix|brownie mix|parchment paper|chocolate chips',
        'Beauty': 'lip balm|lip glowy|face mask|toner|conditioner',
        'Breads & Bakery': 'sourdough|bakery|wheat bread|bagel|croissant',
        'Breakfast': 'jimmy dean|cereal|oatmeal|waffles|farm fresh eggs',
        'Candy & Chocolate': 'kinder bueno|milk chocolate|gummy|haribo|chocolate bar',
        'Canned Goods & Soups': 'chef boyardee|canned|instant lunch|canned soup|tuna in water',
        'Condiments & Sauces': 'hot sauce|salsa|mustard|ketchup|ranch dressing',
        'Cooking Oils & Sauces': 'olive oil|hot sauce|salsa|soy sauce',
        'Deli': 'salami|lunchables|sargento|deli sliced',
        'Desserts': 'brownie|ice cream|cheesecake|gelato',
        'Electronics': 'speaker|wireless game controller|bluetooth|anker',
        'Electronics & Office': 'charger|airtag|wireless|anker',
        'Flowers & Plants': 'bouquet|sunflower|classic red roses|orchid',
        'Food & Pantry': 'instant lunch|pasta|minute light|goldfish baked|spaghetti',
        'Frozen': 'ice cream|frozen pizza|frozen chicken|frozen ground',
        'Frozen Food': 'ice cream|frozen pizza|frozen chicken|frozen ground',
        'Home': 'soy candle|home accents holiday|tissue|paper towels',
        'Home & Lifestyle': 'soy candle|home accents holiday|paper towels|tissue',
        'Household': 'charmin|tide free|paper towels|laundry|parchment paper',
        'Household Essentials': 'charmin|tide free|paper towels|laundry|parchment paper',
        'Instant Meals': 'instant lunch|chef boyardee|frozen pizza|minute light',
        'Kitchen & Dining': 'parchment paper|paper plates|napkins|paper towel|plastic cups',
        'Lifestyle': 'candle|bath bomb|bath fizz|eye gels',
        'Meat & Seafood': 'ground turkey|ground beef|transocean|turkey bacon|foster farms',
        'Miscellaneous': 'batteries|tape|paper towels|usb|wall charger',
        'Pantry': 'spaghetti|instant lunch|peanut butter|granola|minute light',
        'Party & Occasion': 'christmas house party|christmas house|birthday|gift wrap',
        'Pasta, Rice & Grains': 'spaghetti|minute light|maruchan instant|quinoa',
        'Personal Care': 'deodorant|conditioner|shampoo|body wash|moisturizer',
        'Pet': 'petshoppe|dog treats|puppy|cat food',
        'Pets': 'petshoppe|dog treats|puppy|cat food',
        'Prepared Food': 'lunchables|croissant sandwich|uncrustables|rotisserie chicken',
        'Snacks': 'goldfish baked|doritos|takis|chips ahoy|cheetos',
        'Toys & Activities': 'lego |catan|monopoly|game controller',
    }
    extras = {
        'Baby & Toddler': [('Sensitive baby wipes, fragrance free (72 ct)',429),('Size 4 daytime diapers (28 ct)',1199),('Baby wash and shampoo (13.5 fl oz)',679)],
        'Health & Medicine': [('Digital thermometer with flexible tip',999),('Saline nasal mist (1.5 fl oz)',579),('Honey lemon throat drops (30 ct)',369)],
        'First Aid': [('Flexible fabric bandages (30 ct)',379),('Sterile gauze pads, 3 × 3 in (10 ct)',449),('First aid paper tape, 1 in (1 roll)',259)],
        'Clothing & Shoes': [('Cotton crew socks, white (3 pairs)',799),('Classic short sleeve tee, black (M)',999),('Men’s shower sandals, navy (9–10)',1299)],
        'Office': [('College ruled notebook (100 sheets)',349),('Black gel pens, 0.7 mm (4 ct)',529),('Self-stick notes, yellow (3 pads)',399)],
        'Office & Stationery': [('Fine point markers, black (2 ct)',349),('Letter envelopes (50 ct)',299),('Wide ruled composition book (100 sheets)',219)],
        'Oils, Vinegars & Spices': [('Extra virgin olive oil (16.9 fl oz)',1099),('Apple cider vinegar (16 fl oz)',389),('Ground black pepper (2 oz)',349)],
        'Kitchen & Dining': [('Recycled paper napkins (100 ct)',299),('Compostable dinner plates (20 ct)',549)],
        'Condiments & Sauces': [('Yellow mustard (8 oz)',259),('Tomato ketchup (20 oz)',349)],
        'Cooking Oils & Sauces': [('Canola oil (32 fl oz)',469),('Tomato basil pasta sauce (24 oz)',399)],
        'Canned Goods & Soups': [('Low sodium tomato soup (10.75 oz)',229),('Black beans (15 oz)',149)],
        'Vitamins & Supplements': [('Vitamin C 500 mg tablets (100 ct)',849),('Daily multivitamin gummies (70 ct)',1199)],
    }
    stock = conn.execute("SELECT id,name,cents,gallery,description FROM wa_products WHERE gallery!='[]' ORDER BY rowid").fetchall()
    for shop, department, base in conn.execute('''SELECT DISTINCT d.shop,d.name,s.path FROM wa_departments d
            JOIN wa_shops s ON s.id=d.shop WHERE d.path LIKE '%COLLECTION%' ORDER BY d.shop,d.name''').fetchall():
        if conn.execute('SELECT 1 FROM wa_products WHERE shop=? AND shelf=?',(shop,department)).fetchone():
            continue
        label = department.strip()
        matches = {}
        if label in patterns:
            for item in stock:
                if re.search(patterns[label],item[1],re.I):
                    matches.setdefault(item[1],item)
                    if len(matches)==6:
                        break
        if len(matches)<3:
            for name, cents in extras.get(label,[]):
                product = str(uuid5(NAMESPACE_URL,base+'/'+name))
                matches[name] = product,name,cents,'[]',''
        for product,name,cents,gallery,description in matches.values():
            conn.execute('''INSERT OR IGNORE INTO wa_products(shop,shelf,id,path,name,cents,original,badge,stock,gallery,description)
                            VALUES(?,?,?,?,?,?,'','','',?,?)''',
                         (shop,department,product,base+'/'+product,name,cents,gallery,description))
