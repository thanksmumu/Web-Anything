import re


def apply_seed(conn):
    conn.executescript('''
        CREATE TABLE discovery(shop TEXT PRIMARY KEY, category TEXT, image TEXT, rating REAL, minutes INTEGER, price INTEGER, fee INTEGER, eligible INTEGER, keywords TEXT);
        CREATE TABLE wallet(method TEXT, selected INTEGER, owner TEXT NOT NULL DEFAULT "", PRIMARY KEY(owner,method));
        INSERT INTO wallet(method,selected) VALUES ('Visa •••• 4242',1),('Mastercard •••• 5555',0);
        CREATE TABLE profile(name TEXT, address TEXT, owner TEXT NOT NULL DEFAULT "", PRIMARY KEY(owner,name));
        INSERT INTO profile(name,address) VALUES ('Alex Morgan','548 Market St, San Francisco, CA');
        CREATE TABLE delivery(order_id INTEGER PRIMARY KEY, instructions TEXT, payment TEXT, mode TEXT);
    ''')
    menus = {
        'Arturos Tacos': ('Mexican','Tacos|Burritos|Taco plate'),
        'Birdies': ('Chicken','Fried Chicken|Donuts|Iced Coffee'),
        'Thai Eagle Rox': ('Thai','Wok Fried Noodles|Soup|Dinner Special'),
        "Carl's Jr.": ('Burgers','Cheeseburger|Breakfast Biscuit|Fries'),
        'IHOP': ('Breakfast','French Toast|Buttermilk Pancakes|Crepes'),
        "Alessandro's Place": ('Pizza','Speciality Pizza|Calzone|Salad'),
        'Starbucks': ('Coffee','Iced Coffee|Hot Coffee|Breakfast Sandwich'),
        "Berri's Pizza": ('Pizza','12″ Pizza|20″ Pizza|Pasta|Salad'),
        'Taste of the Caribbean': ('Caribbean','Wings|Roti|Sides'),
        'Duchess': ('Breakfast','Donuts|Breakfast Sandwich'),
        "Denny's": ('Breakfast','Omelette|Burger|Pancakes'),
        'Taco Bell': ('Mexican','Burrito|Taco|Veggie Burrito'),
        "Applebee's": ('Burgers','Burger|Wings|Sandwich'),
        'Farmerboys Los Angeles': ('Burgers','Burger|Breakfast Sandwich|Fries')
    }
    for index, (name, (category, dishes)) in enumerate(menus.items()):
        path, image, details = conn.execute('SELECT path,image,details FROM wc_stores WHERE title=? LIMIT 1',(name,)).fetchone()
        key = path.split('/')[-1]
        rating = re.search(r'\b[345]\.\d\b', details)
        score = rating.group() if rating else ''
        minutes = 15 + index * 7 % 30
        conn.execute('INSERT INTO wa_shops VALUES(?,?,?,?,?,?,?,?,?)',(key,path,name,'#111',f'{minutes}–{minutes+10} min','Low','',score,''))
        conn.execute('INSERT INTO wa_settings(shop,notice) VALUES (?,0)',(key,))
        conn.execute('INSERT INTO discovery VALUES(?,?,?,?,?,?,?,?,?)',(key,category,'/static/wave2_c/'+image,score or 0,minutes,1+index%4,99+index%5*100,index%3!=1,details))
        for position, dish in enumerate(dishes.split('|')):
            shelf = 'Featured items' if position < 2 else 'More to enjoy'
            product = f'menu-{index}-{position}'
            conn.execute('INSERT OR IGNORE INTO wa_shelves VALUES(?,?,?)',(key,shelf,path+'?category='+shelf))
            conn.execute('INSERT INTO wa_products VALUES(?,?,?,?,?,?,?,?,?,?,?)',(key,shelf,product,path+'/'+product,dish,495+(position*3+index)%10*100,'','','','[]',''))
    for index,(key,rating,image) in enumerate(conn.execute('SELECT id,rating,image FROM wa_shops JOIN home_stores ON title=name')):
        conn.execute('INSERT INTO discovery VALUES(?,?,?,?,?,?,?,?,?)',(key,'Grocery',image,float(rating[:3] or 0),20+index*3,1+index%2,199+index*100,1,'Grocery Convenience Retail'))
