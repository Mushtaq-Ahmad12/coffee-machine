#!/usr/bin/env python3
"""
Redesigned Coffee Machine Tkinter app
- Modern color palette
- Improved layout, fonts, and styles
- Same functionality (inventory, orders DB, brew simulation, export, restock)

Save as `coffee_machine_ui_redesign.py` and run with Python 3.8+.
Optional: put drink images in `images/espresso.png`, `images/cappuccino.png`, `images/latte.png`.
"""

import os
import json
import time
import sqlite3
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog

try:
    from PIL import Image, ImageTk
    PIL_AVAILABLE = True
except Exception:
    PIL_AVAILABLE = False

ASSETS_DIR = 'images'
STATE_FILE = 'inventory_medium.json'
DB_FILE = 'orders.db'

# ------------------ Models ------------------ #
class Drink:
    def __init__(self, name, water, milk, beans, base_price):
        self.name = name
        self.water = water
        self.milk = milk
        self.beans = beans
        self.base_price = base_price

DRINKS = [
    Drink('Espresso', water=30, milk=0, beans=7, base_price=150),
    Drink('Cappuccino', water=60, milk=80, beans=7, base_price=220),
    Drink('Latte', water=50, milk=120, beans=8, base_price=250),
]

SIZES = {'Small': 1.0, 'Medium': 1.3, 'Large': 1.6}
SUGAR_PRICE_PER_TSP = 5
SIZE_EXTRA = {'Medium': 40, 'Large': 80}
DEFAULT_INVENTORY = {'water': 1500, 'milk': 1000, 'beans': 200, 'sugar': 300, 'cups': 20}

# ------------------ Persistence ------------------ #
class Inventory:
    def __init__(self, path=STATE_FILE):
        self.path = path
        self.levels = DEFAULT_INVENTORY.copy()
        self.load()

    def load(self):
        if os.path.exists(self.path):
            try:
                with open(self.path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        self.levels.update(data)
            except Exception:
                pass

    def save(self):
        try:
            with open(self.path, 'w', encoding='utf-8') as f:
                json.dump(self.levels, f, indent=2)
        except Exception:
            pass

    def can_make(self, need):
        return all(self.levels.get(k, 0) >= v for k, v in need.items())

    def consume(self, need):
        for k, v in need.items():
            self.levels[k] = max(0, int(self.levels.get(k, 0) - int(v)))
        self.save()

    def restock(self, add):
        for k, v in add.items():
            self.levels[k] = int(self.levels.get(k, 0) + int(v))
        self.save()

# ------------------ Orders DB (SQLite) ------------------ #
class OrderDB:
    def __init__(self, path=DB_FILE):
        self.path = path
        self._init_db()

    def _init_db(self):
        con = sqlite3.connect(self.path)
        cur = con.cursor()
        # main orders table
        cur.execute(
            '''CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT,
                drink TEXT,
                size TEXT,
                sugar_tsp INTEGER,
                price INTEGER
            )'''
        )
        # deleted orders (recycle bin)
        cur.execute(
            '''CREATE TABLE IF NOT EXISTS deleted_orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                deleted_at TEXT,
                timestamp TEXT,
                drink TEXT,
                size TEXT,
                sugar_tsp INTEGER,
                price INTEGER
            )'''
        )
        con.commit()
        con.close()

    def add(self, drink, size, sugar_tsp, price):
        ts = datetime.now().isoformat(sep=' ', timespec='seconds')
        con = sqlite3.connect(self.path)
        cur = con.cursor()
        cur.execute("INSERT INTO orders (timestamp,drink,size,sugar_tsp,price) VALUES (?,?,?,?,?)",
                    (ts, drink, size, sugar_tsp, price))
        con.commit()
        con.close()

    def fetch_recent(self, limit=50):
        con = sqlite3.connect(self.path)
        cur = con.cursor()
        cur.execute("SELECT id,timestamp,drink,size,sugar_tsp,price FROM orders ORDER BY id DESC LIMIT ?", (limit,))
        rows = cur.fetchall()
        con.close()
        return rows

    def delete(self, order_id):
        con = sqlite3.connect(self.path)
        cur = con.cursor()
        cur.execute("SELECT timestamp,drink,size,sugar_tsp,price FROM orders WHERE id=?", (order_id,))
        row = cur.fetchone()
        if row:
            deleted_at = datetime.now().isoformat(sep=' ', timespec='seconds')
            cur.execute(
                "INSERT INTO deleted_orders (deleted_at,timestamp,drink,size,sugar_tsp,price) VALUES (?,?,?,?,?,?)",
                (deleted_at, row[0], row[1], row[2], row[3], row[4])
            )
            cur.execute("DELETE FROM orders WHERE id=?", (order_id,))
        con.commit()
        con.close()

    def delete_many(self, ids):
        if not ids:
            return
        con = sqlite3.connect(self.path)
        cur = con.cursor()
        for oid in ids:
            cur.execute("SELECT timestamp,drink,size,sugar_tsp,price FROM orders WHERE id=?", (oid,))
            row = cur.fetchone()
            if row:
                deleted_at = datetime.now().isoformat(sep=' ', timespec='seconds')
                cur.execute(
                    "INSERT INTO deleted_orders (deleted_at,timestamp,drink,size,sugar_tsp,price) VALUES (?,?,?,?,?,?)",
                    (deleted_at, row[0], row[1], row[2], row[3], row[4])
                )
                cur.execute("DELETE FROM orders WHERE id=?", (oid,))
        con.commit()
        con.close()

    def clear_all(self):
        con = sqlite3.connect(self.path)
        cur = con.cursor()
        cur.execute("SELECT timestamp,drink,size,sugar_tsp,price FROM orders")
        rows = cur.fetchall()
        for row in rows:
            deleted_at = datetime.now().isoformat(sep=' ', timespec='seconds')
            cur.execute(
                "INSERT INTO deleted_orders (deleted_at,timestamp,drink,size,sugar_tsp,price) VALUES (?,?,?,?,?,?)",
                (deleted_at, row[0], row[1], row[2], row[3], row[4])
            )
        cur.execute("DELETE FROM orders")
        con.commit()
        con.close()

# ------------------ UI App ------------------ #
class CoffeeMachineApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('☕ Modern Coffee Machine')
        self.geometry('980x620')
        self.minsize(920, 560)

        # Setup styles and colors
        self._init_style()

        # optional icon
        try:
            if os.path.exists('img.png'):
                self.iconphoto(False, tk.PhotoImage(file='img.png'))
        except Exception:
            pass

        self.inventory = Inventory()
        self.db = OrderDB()

        self.selected_drink = tk.StringVar(value=DRINKS[0].name)
        self.selected_size = tk.StringVar(value='Small')
        self.sugar = tk.IntVar(value=1)

        self._load_images()
        self._build_ui()
        self._update_price()
        self._refresh_inventory()
        self._load_recent_orders()

        # neat keyboard shortcuts
        self.bind('<Control-r>', lambda e: self._restock_dialog())
        self.bind('<Control-e>', lambda e: self._export_orders_csv())

    def _init_style(self):
        style = ttk.Style(self)
        style.theme_use('clam')

        # palette
        self.BG = '#f6f8fb'          # page background
        self.CARD = '#ffffff'        # card background
        self.PRIMARY = '#6C5CE7'     # purple-ish
        self.SECOND = '#00B894'      # green accent
        self.MUTED = '#8f9bb3'       # muted text

        self.configure(bg=self.BG)

        # general styles
        style.configure('TFrame', background=self.BG)
        style.configure('Card.TFrame', background=self.CARD, relief='flat')
        style.configure('Accent.TLabel', background=self.BG, foreground=self.MUTED, font=('Segoe UI', 9))
        style.configure('Title.TLabel', background=self.BG, foreground='#222222', font=('Segoe UI', 14, 'bold'))
        style.configure('CardTitle.TLabel', background=self.CARD, foreground='#222222', font=('Segoe UI', 11, 'bold'))
        style.configure('TButton', padding=6, relief='flat', font=('Segoe UI', 10))
        style.map('TButton', background=[('active', '!disabled', self.PRIMARY), ('!disabled', self.PRIMARY)])

        # Treeview styles
        style.configure('Treeview', font=('Segoe UI', 10), background=self.CARD, foreground='#111111', fieldbackground=self.CARD)
        style.configure('Treeview.Heading', font=('Segoe UI', 10, 'bold'), background=self.PRIMARY, foreground='white')
        style.layout('Treeview', [('Treeview.treearea', {'sticky': 'nswe'})])

        # Progressbar
        style.configure('TProgressbar', troughcolor=self.CARD, background=self.PRIMARY, thickness=10)

    def _load_images(self):
        self.images = {}
        if not PIL_AVAILABLE:
            return
        for d in DRINKS:
            for ext in ('png', 'jpg', 'jpeg'):
                p = os.path.join(ASSETS_DIR, f"{d.name.lower()}.{ext}")
                if os.path.exists(p):
                    try:
                        img = Image.open(p).resize((96,96), Image.LANCZOS)
                        self.images[d.name] = ImageTk.PhotoImage(img)
                    except Exception:
                        pass
                    break

    def _build_ui(self):
        # top container
        top = ttk.Frame(self, padding=(18,12))
        top.pack(fill='both', expand=True)

        left = ttk.Frame(top, style='Card.TFrame', padding=12)
        left.pack(side='left', fill='y', padx=(0,12), pady=6)
        left.config(width=360)

        right = ttk.Frame(top, padding=0)
        right.pack(side='right', fill='both', expand=True, pady=6)

        # Header
        header = ttk.Frame(right, padding=(6,6), style='TFrame')
        header.pack(fill='x')
        ttk.Label(header, text='Your Coffee Counter', style='Title.TLabel').pack(side='left')
        ttk.Label(header, text='Quick actions: Ctrl+R Restock  |  Ctrl+E Export', style='Accent.TLabel').pack(side='right')

        # left: drinks & customization
        ttk.Label(left, text='Choose Drink', style='CardTitle.TLabel').pack(anchor='w')
        drinks_frame = ttk.Frame(left)
        drinks_frame.pack(fill='x', pady=(8,8))

        for d in DRINKS:
            fr = ttk.Frame(drinks_frame, padding=6)
            fr.pack(fill='x', pady=4)
            rb = ttk.Radiobutton(fr, text=d.name, value=d.name, variable=self.selected_drink, command=self._on_selection)
            rb.pack(side='left')
            if d.name in self.images:
                lbl = ttk.Label(fr, image=self.images[d.name], background=self.CARD)
                lbl.image = self.images[d.name]
                lbl.pack(side='right')

        cust = ttk.LabelFrame(left, text='Customize', padding=10, style='Card.TFrame')
        cust.pack(fill='x', pady=(10,8))
        ttk.Label(cust, text='Size:').grid(row=0, column=0, sticky='w')
        for i, s in enumerate(SIZES.keys()):
            ttk.Radiobutton(cust, text=s, value=s, variable=self.selected_size, command=self._update_price).grid(row=0, column=i+1, padx=4)

        ttk.Label(cust, text='Sugar (tsp):').grid(row=1, column=0, sticky='w', pady=(8,0))
        sugar_scale = ttk.Scale(cust, from_=0, to=5, orient='horizontal', variable=self.sugar, command=lambda e: self._update_price())
        sugar_scale.grid(row=1, column=1, columnspan=3, sticky='we', padx=4, pady=(8,0))

        # Inventory card
        inv = ttk.LabelFrame(left, text='Inventory', padding=10, style='Card.TFrame')
        inv.pack(fill='x', pady=8)
        self.inv_vars = {k: tk.StringVar() for k in DEFAULT_INVENTORY.keys()}
        for k in DEFAULT_INVENTORY.keys():
            row = ttk.Frame(inv)
            row.pack(fill='x', pady=2)
            ttk.Label(row, text=k.capitalize()+':', width=12).pack(side='left')
            ttk.Label(row, textvariable=self.inv_vars[k]).pack(side='left')
        ttk.Button(left, text='Restock (Ctrl+R)', command=self._restock_dialog).pack(pady=8, fill='x')

        # Right area: preview and orders
        content = ttk.Frame(right)
        content.pack(fill='both', expand=True, padx=(6,0))

        # preview card
        preview_card = ttk.Frame(content, style='Card.TFrame', padding=12)
        preview_card.pack(fill='x', pady=(6,10))

        self.preview_canvas = tk.Canvas(preview_card, width=580, height=220, bg=self.CARD, highlightthickness=0)
        self.preview_canvas.pack()

        actions = ttk.Frame(preview_card)
        actions.pack(fill='x', pady=(10,4))
        ttk.Label(actions, text='Total:', style='CardTitle.TLabel').pack(side='left')
        self.price_var = tk.StringVar(value='PKR 0')
        ttk.Label(actions, textvariable=self.price_var, font=('Segoe UI', 12, 'bold')).pack(side='left', padx=10)
        ttk.Button(actions, text='Brew & Pay', command=self._pay_and_brew).pack(side='right')

        self.progress = ttk.Progressbar(preview_card, orient='horizontal', length=560, mode='determinate')
        self.progress.pack(pady=(8,4))

        # orders card
        orders_card = ttk.Frame(content, style='Card.TFrame', padding=10)
        orders_card.pack(fill='both', expand=True)

        toolbar = ttk.Frame(orders_card)
        toolbar.pack(fill='x', pady=(0,8))
        ttk.Button(toolbar, text='Delete Selected', command=self._delete_selected_orders).pack(side='left', padx=(0,6))
        ttk.Button(toolbar, text='Export CSV (Ctrl+E)', command=self._export_orders_csv).pack(side='left', padx=6)
        ttk.Button(toolbar, text='Clear All', command=self._clear_all_orders).pack(side='left', padx=6)

        cols = ('id', 'time', 'drink', 'size', 'sugar', 'price')
        self.orders_tree = ttk.Treeview(orders_card, columns=cols, show='headings', height=12, selectmode='extended')
        self.orders_tree.heading('id', text='ID');    self.orders_tree.column('id', width=60, anchor='center')
        self.orders_tree.heading('time', text='Time');self.orders_tree.column('time', width=170)
        self.orders_tree.heading('drink', text='Drink');self.orders_tree.column('drink', width=140)
        self.orders_tree.heading('size', text='Size');self.orders_tree.column('size', width=90, anchor='center')
        self.orders_tree.heading('sugar', text='Sugar');self.orders_tree.column('sugar', width=70, anchor='center')
        self.orders_tree.heading('price', text='Price');self.orders_tree.column('price', width=100, anchor='e')
        self.orders_tree.pack(side='left', fill='both', expand=True)

        sb = ttk.Scrollbar(orders_card, orient='vertical', command=self.orders_tree.yview)
        self.orders_tree.configure(yscroll=sb.set)
        sb.pack(side='right', fill='y')

        self.orders_tree.bind('<Delete>', lambda e: self._delete_selected_orders())

    # ---------- Helpers / Actions ----------
    def _on_selection(self):
        self._draw_preview()
        self._update_price()

    def _draw_preview(self):
        self.preview_canvas.delete('all')
        drink_name = self.selected_drink.get()
        size = self.selected_size.get()
        x, y = 120, 60
        # subtle card shadow
        self.preview_canvas.create_rectangle(6, 6, 574, 214, outline='', fill=self.CARD)
        if drink_name in self.images:
            self.preview_canvas.create_image(x, y, image=self.images[drink_name])
        else:
            self.preview_canvas.create_text(x, y, text='☕', font=('Segoe UI', 48, 'bold'))
            self.preview_canvas.create_text(240, 40, text=drink_name, font=('Segoe UI', 18, 'bold'), anchor='w')
        opts = f"Size: {size} | Sugar: {self.sugar.get()} tsp"
        self.preview_canvas.create_text(420, 150, text=opts, font=('Segoe UI', 11), anchor='w')

    def _calc_need_and_price(self):
        drink = next(filter(lambda d: d.name == self.selected_drink.get(), DRINKS))
        size = self.selected_size.get()
        sugar = int(self.sugar.get())
        mult = SIZES[size]
        need = {
            'water': int(drink.water * mult),
            'milk':  int(drink.milk  * mult),
            'beans': int(drink.beans * mult),
            'sugar': sugar * 4,
            'cups': 1,
        }
        price = int(drink.base_price + (SIZE_EXTRA.get(size,0)) + sugar * SUGAR_PRICE_PER_TSP)
        return need, price

    def _update_price(self):
        _, price = self._calc_need_and_price()
        self.price_var.set(f'PKR {price}')
        self._draw_preview()

    def _pay_and_brew(self):
        need, price = self._calc_need_and_price()
        if not self.inventory.can_make(need):
            lacking = [k for k,v in need.items() if self.inventory.levels.get(k,0) < v]
            messagebox.showerror('Out of Stock', 'Not enough: ' + ', '.join(lacking))
            return
        paid = simpledialog.askinteger('Payment', f'Total PKR {price}. Enter amount tendered:')
        if paid is None:
            return
        if paid < price:
            messagebox.showwarning('Insufficient', 'Payment is less than price.')
            return
        change = paid - price
        self._simulate_brew()
        self.inventory.consume(need)
        self.db.add(self.selected_drink.get(), self.selected_size.get(), int(self.sugar.get()), price)
        self._refresh_inventory()
        self._load_recent_orders()
        messagebox.showinfo('Enjoy', f'Your {self.selected_size.get()} {self.selected_drink.get()} is ready!\nChange: PKR {change}')

    def _simulate_brew(self):
        self.progress['value'] = 0
        self.update_idletasks()
        for i in range(0,101,5):
            self.progress['value'] = i
            self.update_idletasks()
            time.sleep(0.05)

    def _refresh_inventory(self):
        for k,var in self.inv_vars.items():
            var.set(str(self.inventory.levels.get(k,0)))

    def _restock_dialog(self):
        d = tk.Toplevel(self)
        d.title('Restock Inventory')
        d.transient(self)
        d.grab_set()
        entries = {}
        for i,k in enumerate(DEFAULT_INVENTORY.keys()):
            ttk.Label(d, text=k.capitalize()+':').grid(row=i, column=0, padx=6, pady=6, sticky='w')
            e = ttk.Entry(d)
            e.grid(row=i, column=1, padx=6, pady=6)
            e.insert(0, '0')
            entries[k] = e
        def do_restock():
            try:
                add = {k: int(entries[k].get() or 0) for k in entries}
            except ValueError:
                messagebox.showerror('Error', 'Enter valid integers')
                return
            self.inventory.restock(add)
            self._refresh_inventory()
            d.destroy()
        ttk.Button(d, text='Apply', command=do_restock).grid(row=len(entries), column=0, columnspan=2, pady=8)

    def _load_recent_orders(self):
        for row in self.orders_tree.get_children():
            self.orders_tree.delete(row)
        rows = self.db.fetch_recent(200)
        for order_id, ts, drink, size, sugar, price in rows:
            self.orders_tree.insert('', 'end', iid=str(order_id), values=(order_id, ts, drink, size, sugar, price))

    def _delete_selected_orders(self):
        selected = self.orders_tree.selection()
        if not selected:
            messagebox.showwarning("No Selection", "Please select order(s) to delete.")
            return
        ids = [int(iid) for iid in selected]
        confirm = messagebox.askyesno("Confirm Delete", f"Delete {len(ids)} selected order(s)? (they will be archived)")
        if not confirm:
            return
        self.db.delete_many(ids)
        self._load_recent_orders()

    def _export_orders_csv(self):
        path = filedialog.asksaveasfilename(defaultextension='.csv', filetypes=[('CSV', '*.csv')], title='Export Orders')
        if not path:
            return
        con = sqlite3.connect(self.db.path)
        cur = con.cursor()
        cur.execute('SELECT timestamp,drink,size,sugar_tsp,price FROM orders ORDER BY id')
        rows = cur.fetchall()
        con.close()
        try:
            with open(path, 'w', encoding='utf-8') as f:
                f.write('timestamp,drink,size,sugar_tsp,price\n')
                for r in rows:
                    f.write(','.join(map(str, r)) + '\n')
            messagebox.showinfo('Exported', f'Orders exported to:\n{path}')
        except Exception as e:
            messagebox.showerror('Error', str(e))

    def _clear_all_orders(self):
        if not messagebox.askyesno('Confirm', 'Move ALL orders to deleted log?'):
            return
        self.db.clear_all()
        self._load_recent_orders()

# ------------------ Run ------------------ #
if __name__ == '__main__':
    app = CoffeeMachineApp()
    app.mainloop()











