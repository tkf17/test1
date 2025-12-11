from flask import Flask, render_template, request, redirect, url_for, session, jsonify
import mysql.connector  # 导入 MySQL 连接库

app = Flask(__name__)
app.secret_key = 'your_secret_key'  # 用于会话管理

# 连接到 MySQL 数据库
db = mysql.connector.connect(
    host="localhost",
    user="root",
    password="1234",
    database="lw"  # 请替换为你的数据库名称
)
cursor = db.cursor(dictionary=True)

# 创建表（如果不存在），指定字符集为 utf8mb4
# 创建用户表
cursor.execute('''
CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(255) NOT NULL UNIQUE,
    password VARCHAR(255) NOT NULL
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
''')
# 创建商品表
cursor.execute('''
CREATE TABLE IF NOT EXISTS products (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    price DECIMAL(10, 2) NOT NULL,
    category VARCHAR(255)
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
''')
# 创建购物车表
cursor.execute('''
CREATE TABLE IF NOT EXISTS carts (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    product_id INT NOT NULL,
    quantity INT DEFAULT 1,
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (product_id) REFERENCES products(id)
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
''')
# 创建订单表
cursor.execute('''
CREATE TABLE IF NOT EXISTS orders (
    order_id VARCHAR(255) PRIMARY KEY,
    user_id INT NOT NULL,
    total_amount DECIMAL(10, 2) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_paid BOOLEAN DEFAULT FALSE,
    FOREIGN KEY (user_id) REFERENCES users(id)
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
''')
# 创建订单详情表
cursor.execute('''
CREATE TABLE IF NOT EXISTS order_details (
    id INT AUTO_INCREMENT PRIMARY KEY,
    order_id VARCHAR(255) NOT NULL,
    product_id INT NOT NULL,
    quantity INT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_paid BOOLEAN DEFAULT FALSE,
    FOREIGN KEY (order_id) REFERENCES orders(order_id),
    FOREIGN KEY (product_id) REFERENCES products(id)
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
''')
# 创建管理员账户
cursor.execute("INSERT IGNORE INTO users (username, password) VALUES ('admin','admin')")

db.commit()

# # 添加管理员账户#####会陷入循环锁死
# admin_username = 'admin'
# admin_password = 'admin'
# try:
#     cursor.execute("INSERT INTO users (username, password) VALUES (%s, %s)", (admin_username, admin_password))
#     db.commit()
# except mysql.connector.IntegrityError:
#     # 如果管理员账户已经存在，则忽略
#     pass

# 主页
@app.route('/', methods=['GET'])
def index():
    # 从请求的查询参数中获取搜索关键词，默认为空字符串
    search_query = request.args.get('search', '')
    # 从请求的查询参数中获取商品分类，默认为空字符串
    category = request.args.get('category', '')
    query = "SELECT * FROM products"
    conditions = []
    params = []
    # 如果搜索关键词不为空
    if search_query:
        conditions.append("name LIKE %s")
        params.append(f"%{search_query}%")
    # 如果商品分类不为空
    if category:
        conditions.append("category = %s")
        params.append(category)
    # 如果 conditions 列表不为空，说明有查询条件
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    cursor.execute(query, params)
    filtered_products = cursor.fetchall()

    message = None
    if not filtered_products:
        message = "未找到相关商品，以下是所有商品。"
        cursor.execute("SELECT * FROM products")
        filtered_products = cursor.fetchall()

    # 获取所有不同的分类
    cursor.execute("SELECT DISTINCT category FROM products")
    # 获取查询结果，将每个分类提取出来，存储在 categories 列表中
    categories = [row['category'] for row in cursor.fetchall()]

    # 渲染 index.html 模板，将查询结果、提示信息、商品分类和搜索关键词传递给模板
    return render_template('index.html', products=filtered_products, message=message, category=category, search_query=search_query, categories=categories)

# 添加到购物车
@app.route('/add_to_cart/<int:product_id>')
def add_to_cart(product_id):
    # 检查用户是否已登录
    if 'username' in session:
        username = session['username']
        cursor.execute("SELECT id FROM users WHERE username = %s", (username,))
        user = cursor.fetchone()
        if user:
            user_id = user['id']
            # 获取用户选择的数量，默认为 1
            quantity = int(request.args.get('quantity', 1))
            # 检查购物车中是否已经存在该商品
            cursor.execute("SELECT id, quantity FROM carts WHERE user_id = %s AND product_id = %s", (user_id, product_id))
            cart_item = cursor.fetchone()
            if cart_item:
                # 如果存在，增加数量
                new_quantity = cart_item['quantity'] + quantity
                cursor.execute("UPDATE carts SET quantity = %s WHERE id = %s", (new_quantity, cart_item['id']))
            else:
                # 如果不存在，插入新记录
                cursor.execute("INSERT INTO carts (user_id, product_id, quantity) VALUES (%s, %s, %s)", (user_id, product_id, quantity))
            db.commit()
            return jsonify({"status": "success", "message": "操作成功"})
    return jsonify({"status": "error", "message": "未登录或操作失败"})
    #category = request.args.get('category', '')
    #search_query = request.args.get('search', '')
    #return redirect(url_for('index', category=category, search=search_query))

# 查看购物车
@app.route('/cart', methods=['GET', 'POST'])
def view_cart():
    if 'username' in session:
        username = session['username']
        cursor.execute("SELECT id FROM users WHERE username = %s", (username,))
        user = cursor.fetchone()
        if user:
            user_id = user['id']
            if request.method == 'POST':
                product_ids = request.form.getlist('product_ids')
                action = request.form.get('action')
                if action == 'delete' and product_ids:
                    placeholders = ', '.join(['%s'] * len(product_ids))
                    query = f"DELETE FROM carts WHERE user_id = %s AND product_id IN ({placeholders})"
                    params = [user_id] + product_ids
                    cursor.execute(query, params)
                    db.commit()
                elif action == 'pay' and product_ids:
                    import uuid
                    order_id = str(uuid.uuid4())
                    total = 0
                    # 先插入订单记录到 orders 表
                    cursor.execute("INSERT INTO orders (order_id, user_id, total_amount) VALUES (%s, %s, %s)", (order_id, user_id, total))
                    for product_id in product_ids:
                        cursor.execute("SELECT products.price, carts.quantity FROM products JOIN carts ON products.id = carts.product_id WHERE carts.user_id = %s AND carts.product_id = %s", (user_id, int(product_id)))
                        item = cursor.fetchone()
                        if item:
                            total += item["price"] * item["quantity"]
                            # 插入订单详情记录时设置 is_paid 为 False
                            cursor.execute("INSERT INTO order_details (order_id, product_id, quantity, is_paid) VALUES (%s, %s, %s, %s)", (order_id, int(product_id), item["quantity"], False))
                    # 更新订单总金额
                    cursor.execute("UPDATE orders SET total_amount = %s WHERE order_id = %s", (total, order_id))
                    db.commit()
                    # 修改重定向到 payment_order_details 页面
                    return redirect(url_for('payment_order_details', order_id=order_id))
            cursor.execute('''
            SELECT products.*, carts.quantity 
            FROM products
            JOIN carts ON products.id = carts.product_id
            WHERE carts.user_id = %s
            ''', (user_id,))
            cart = cursor.fetchall()
            total = sum(item["price"] * item["quantity"] for item in cart)  # 计算总额
            return render_template('cart.html', cart=cart, total=total)
    return redirect(url_for('login'))

# 删除购物车商品
@app.route('/delete_selected_items', methods=['POST'])
def delete_selected_items():
    if 'username' in session:
        username = session['username']
        cursor.execute("SELECT id FROM users WHERE username = %s", (username,))
        user = cursor.fetchone()
        if user:
            user_id = user['id']
            product_ids = request.form.getlist('product_ids')
            if product_ids:
                placeholders = ', '.join(['%s'] * len(product_ids))
                query = f"DELETE FROM carts WHERE user_id = %s AND product_id IN ({placeholders})"
                params = [user_id] + [int(id) for id in product_ids]
                cursor.execute(query, params)
                db.commit()
    return redirect(url_for('view_cart'))

# 付款时的订单详情页
@app.route('/payment_order_details/<order_id>')
def payment_order_details(order_id):
    if 'username' in session:
        username = session['username']
        cursor.execute("SELECT id FROM users WHERE username = %s", (username,))
        user = cursor.fetchone()
        if user:
            user_id = user['id']
            cursor.execute('''
            SELECT products.*, order_details.quantity 
            FROM products
            JOIN order_details ON products.id = order_details.product_id
            WHERE order_details.order_id = %s
            ''', (order_id,))
            order_items = cursor.fetchall()
            cursor.execute("SELECT * FROM orders WHERE order_id = %s", (order_id,))
            order = cursor.fetchone()
            total = order["total_amount"]
            return render_template('payment_order_details.html', order=order, order_items=order_items, total=total)
    return redirect(url_for('login'))

# 查询时的订单详情页
@app.route('/order_details/<order_id>')
def order_details(order_id):
    if 'username' in session:
        username = session['username']
        cursor.execute("SELECT id FROM users WHERE username = %s", (username,))
        user = cursor.fetchone()
        if user:
            user_id = user['id']
            cursor.execute('''
            SELECT products.*, order_details.quantity 
            FROM products
            JOIN order_details ON products.id = order_details.product_id
            WHERE order_details.order_id = %s
            ''', (order_id,))
            order_items = cursor.fetchall()
            cursor.execute("SELECT total_amount, is_paid FROM orders WHERE order_id = %s", (order_id,))
            order_info = cursor.fetchone()
            total = order_info["total_amount"]
            is_paid = order_info["is_paid"]
            payment_status = "已付款" if is_paid else "付款取消"
            return render_template('order_details.html', order_id=order_id, order_items=order_items, total=total, payment_status=payment_status)
    return redirect(url_for('login'))

# 确认付款
@app.route('/confirm_payment/<order_id>', methods=['POST'])
def confirm_payment(order_id):
    if 'username' in session:
        username = session['username']
        cursor.execute("SELECT id FROM users WHERE username = %s", (username,))
        user = cursor.fetchone()
        if user:
            user_id = user['id']
            cursor.execute("SELECT product_id FROM order_details WHERE order_id = %s", (order_id,))
            product_ids = [item["product_id"] for item in cursor.fetchall()]
            if product_ids:
                placeholders = ', '.join(['%s'] * len(product_ids))
                query = f"DELETE FROM carts WHERE user_id = %s AND product_id IN ({placeholders})"
                params = [user_id] + product_ids
                cursor.execute(query, params)
            # 更新订单详情表的 is_paid 字段为 True
            cursor.execute("UPDATE order_details SET is_paid = TRUE WHERE order_id = %s", (order_id,))
            cursor.execute("UPDATE orders SET is_paid = TRUE WHERE order_id = %s", (order_id,))
            db.commit()
            # 返回 JSON 响应，包含提示信息和跳转链接
            return jsonify({"status": "success", "message": "付款成功", "redirect_url": url_for('view_cart')})
    return jsonify({"status": "error", "message": "未登录或操作失败"})

# 取消付款
@app.route('/cancel_payment/<order_id>', methods=['POST'])
def cancel_payment(order_id):
    if 'username' in session:
        username = session['username']
        cursor.execute("SELECT id FROM users WHERE username = %s", (username,))
        user = cursor.fetchone()
        if user:
            user_id = user['id']
            # 更新订单详情表的 is_paid 字段为 False
            cursor.execute("UPDATE order_details SET is_paid = FALSE WHERE order_id = %s", (order_id,))
            cursor.execute("UPDATE orders SET is_paid = FALSE WHERE order_id = %s", (order_id,))
            db.commit()
            # 返回 JSON 响应，包含提示信息和跳转链接
            return jsonify({"status": "success", "message": "付款已取消", "redirect_url": url_for('view_cart')})
    return jsonify({"status": "error", "message": "未登录或操作失败"})

# 用户查询自己的订单详情
@app.route('/user_orders')
def user_orders():
    if 'username' in session:
        username = session['username']
        cursor.execute("SELECT id FROM users WHERE username = %s", (username,))
        user = cursor.fetchone()
        if user:
            user_id = user['id']
            cursor.execute("SELECT * FROM orders WHERE user_id = %s ORDER BY created_at DESC", (user_id,))
            orders = cursor.fetchall()
            return render_template('user_orders.html', orders=orders)
    return redirect(url_for('login'))

# 用户注册
@app.route('/register', methods=['GET', 'POST'])
def register():
    error = None
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        if not username or not password:
            error = "用户名和密码不能为空。"
        else:
            try:
                cursor.execute("INSERT INTO users (username, password) VALUES (%s, %s)", (username, password))
                db.commit()
                return redirect(url_for('login'))
            except mysql.connector.IntegrityError:
                error = "用户名已存在，请选择其他用户名。"
            except Exception as e:
                db.rollback()  # 回滚事务
                error = f"发生错误: {str(e)}"
    return render_template('register.html', error=error)

# 用户登录
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        cursor.execute("SELECT * FROM users WHERE username = %s AND password = %s", (username, password))
        user = cursor.fetchone()
        if user:
            session['username'] = username
            if username == 'admin':
                return redirect(url_for('admin_dashboard'))
            return redirect(url_for('index'))
        return render_template('login.html', error="用户名或密码错误，请重新登录。")
    return render_template('login.html')

# 用户登出
@app.route('/logout')
def logout():
    session.pop('username', None)
    return redirect(url_for('index'))

# 管理员仪表盘
@app.route('/admin/dashboard')
def admin_dashboard():
    if 'username' not in session or session['username'] != 'admin':
        return redirect(url_for('login'))
    cursor.execute("SELECT * FROM products")
    products = cursor.fetchall()
    return render_template('admin_dashboard.html', products=products)

# 管理员添加商品
@app.route('/admin/add_product', methods=['POST'])
def admin_add_product():
    if 'username' not in session or session['username'] != 'admin':
        return redirect(url_for('login'))
    name = request.form.get('name')
    price = float(request.form.get('price'))
    category = request.form.get('category', '')
    cursor.execute("INSERT INTO products (name, price, category) VALUES (%s, %s, %s)", (name, price, category))
    db.commit()
    return redirect(url_for('admin_dashboard'))

# 管理员删除商品
@app.route('/admin/delete_product/<int:product_id>')
def admin_delete_product(product_id):
    if 'username' not in session or session['username'] != 'admin':
        return redirect(url_for('login'))
    cursor.execute("DELETE FROM products WHERE id = %s", (product_id,))
    db.commit()
    return redirect(url_for('admin_dashboard'))

# 管理员查询订单页面
@app.route('/admin/orders', methods=['GET', 'POST'])
def admin_orders():
    if 'username' not in session or session['username'] != 'admin':
        return redirect(url_for('login'))
    if request.method == 'POST':
        order_id = request.form.get('order_id')
        cursor.execute("SELECT * FROM orders WHERE order_id = %s", (order_id,))
        order = cursor.fetchone()
        if order:
            cursor.execute('''
            SELECT products.*, order_details.quantity 
            FROM products
            JOIN order_details ON products.id = order_details.product_id
            WHERE order_details.order_id = %s
            ''', (order_id,))
            order_items = cursor.fetchall()
            return render_template('admin_order_details.html', order=order, order_items=order_items)
    cursor.execute("SELECT * FROM orders ORDER BY created_at DESC")
    orders = cursor.fetchall()
    return render_template('admin_orders.html', orders=orders)

# 管理员订单详情页面
@app.route('/admin/order_details/<order_id>')
def admin_order_details(order_id):
    if 'username' in session and session['username'] == 'admin':
        cursor.execute('''
        SELECT products.*, order_details.quantity 
        FROM products
        JOIN order_details ON products.id = order_details.product_id
        WHERE order_details.order_id = %s
        ''', (order_id,))
        order_items = cursor.fetchall()
        cursor.execute("SELECT total_amount, is_paid FROM orders WHERE order_id = %s", (order_id,))
        order_info = cursor.fetchone()
        total = order_info["total_amount"]
        is_paid = order_info["is_paid"]
        payment_status = "已付款" if is_paid else "付款取消"
        return render_template('admin_order_details.html', order_id=order_id, order_items=order_items, total=total, payment_status=payment_status)
    return redirect(url_for('login'))

if __name__ == '__main__':
    app.run(debug=True)