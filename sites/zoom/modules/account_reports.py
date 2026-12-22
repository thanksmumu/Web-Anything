from contextlib import closing
import json

from flask import redirect, render_template, request


def install(app, get_conn):
    @app.get('/account/report')
    @app.get('/account/report/reportedparticipants')
    def reports():
        participants = request.path.endswith('reportedparticipants')
        return render_template('account_reports.html', participants=participants,
                               title='Reported Participants' if participants else '报告')

    @app.get('/billing/report')
    @app.route('/billing/payment', methods=['GET', 'POST'])
    def billing_account():
        with closing(get_conn()) as conn, conn:
            if request.method == 'POST':
                fields = ('first','last','email','street','country','city','postal','region','type','currency','company','phone','extra','line2')
                values = {key:request.form.get(key,'').strip()[:180] for key in fields}
                if not all(values[key] for key in fields[:10]) or '@' not in values['email']:
                    return 'Required field', 400
                conn.execute('INSERT OR REPLACE INTO workplace_options VALUES(?,?)', ('billing_details', json.dumps(values)))
                return redirect('/billing/payment')
            saved = conn.execute("SELECT value FROM workplace_options WHERE name='billing_details'").fetchone()
            return render_template('billing_account.html', title='Plans and Billing',
                                   history=request.path.endswith('report'), billing=json.loads(saved[0]) if saved else {})

    @app.get('/billing/refer')
    def billing_refer():
        return redirect('/refer')

    @app.get('/zh-cn/products/ai-assistant/')
    def assistant_information():
        return render_template('billing_product.html',title='Zoom AI Companion',assistant=True)

    @app.get('/opc/buy')
    @app.get('/opc/buy/config')
    def plan_boundary():
        plan=request.args.get('plan')
        number={'pro':6,'large500':7,'zsched':10}.get(plan,request.args.get('product',type=int))
        with closing(get_conn()) as conn:
            product=conn.execute('SELECT * FROM workplace_products WHERE id=?',(number,)).fetchone()
        if not product:
            return redirect('/billing/discover_more_products')
        return render_template('billing_product.html', title='Your products', product=product)
