def apply_seed(conn):
    assortments = {
        ('Gopuff', 'Dairy & Eggs'): ('Eggland\'s Best Farm Fresh', 'Rockview Whole Vitamin', 'Chobani Non Fat Greek', 'Daisy Pure & Natural Sour', 'Philadelphia Cream Cheese Spread', 'Sargento Colby Jack'),
        ('Gopuff', 'Pasta, Rice & Grains'): ('Minute Light & Fluffy', 'Chef Boyardee Spaghetti', 'Maruchan Instant Lunch'),
        ('Target', 'Deli'): ('Freybe Salami', 'Lunchables Cracker Stackers', 'Sargento Colby Jack', 'Sargento Mild Cheddar', 'Philadelphia Cream Cheese Spread'),
        ('CVS', 'Beauty'): ('Laneige Intense Hydration', 'Laneige Lip Glowy', 'Medicube Pdrn Pink', 'L\'Oréal Paris Elvive', 'Secret Ph Balanced'),
        ('Smart & Final', 'Snacks & Candy'): ('Doritos Tortilla Chips', 'Takis Extreme Spicy', 'Kinder Bueno Crispy', 'Chips Ahoy! Real Chocolate', 'Lay\'s Potato Chips', 'Cheetos Crunchy Cheese'),
        ('Smart & Final', 'Meat & Seafood'): ('First Street Ground Turkey', 'Transocean Gluten Free', 'Jennie-O Turkey Bacon', 'Bar-S Classic Jumbo', 'Foster Farms Buffalo', 'Wild Harvest Frozen Ground'),
        ('Target', 'Meat & Seafood'): ('Wild Harvest Frozen Ground', 'Jennie-O Turkey Bacon', 'Transocean Gluten Free', 'Bar-S Classic Jumbo', 'Foster Farms Buffalo'),
    }
    for (merchant, department), prefixes in assortments.items():
        shop, base = conn.execute('SELECT id,path FROM wa_shops WHERE name=?',(merchant,)).fetchone()
        for prefix in prefixes:
            item = conn.execute('''SELECT id,name,cents,gallery,description FROM wa_products
                WHERE name LIKE ? AND gallery!='[]' ORDER BY shop=? DESC,rowid LIMIT 1''',(prefix+'%',shop)).fetchone()
            if not item:
                continue
            product, name, cents, gallery, description = item
            conn.execute('''INSERT OR IGNORE INTO wa_products(shop,shelf,id,path,name,cents,original,badge,stock,gallery,description)
                            VALUES(?,?,?,?,?,?,'','','',?,?)''',
                         (shop,department,product,base+'/'+product,name,cents,gallery,description))
