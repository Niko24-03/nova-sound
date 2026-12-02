from flask import Flask, render_template, request, redirect, url_for, session, flash
import mysql.connector
import hashlib
from functools import wraps

app = Flask(__name__)
app.secret_key = "nova_sound_clave_secreta_2026"

def get_db():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="Rayados_100",
        database="nova_sound"
    )

def registrar_auditoria(cursor, id_usuario, tabla, id_reg, accion, val_ant, val_nuevo, motivo):
    cursor.execute("""
        INSERT INTO Auditoria (id_usuario, tabla_afectada, id_registro, accion, valor_anterior, valor_nuevo, motivo)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
    """, (id_usuario, tabla, id_reg, accion, str(val_ant), str(val_nuevo), motivo))

def login_requerido(roles_permitidos=None):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if "id_usuario" not in session:
                flash("Debes iniciar sesión para acceder.", "warning")
                return redirect(url_for("login"))
            if roles_permitidos and session.get("rol") not in roles_permitidos and session.get("rol") != "Administrador":
                flash(f"Acceso denegado: tu rol ({session.get('rol')}) no tiene permiso.", "danger")
                return redirect(url_for("dashboard"))
            return f(*args, **kwargs)
        return decorated_function
    return decorator

@app.route("/", methods=["GET", "POST"])
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        correo = request.form["correo"].strip()
        password = request.form["password"].strip()
        pass_hash = hashlib.sha256(password.encode()).hexdigest()

        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM Usuarios WHERE correo = %s AND password_hash = %s AND activo = 1", (correo, pass_hash))
        user = cursor.fetchone()
        cursor.close()
        conn.close()

        if user:
            session["id_usuario"] = user["id_usuario"]
            session["nombre"] = user["nombre"]
            session["rol"] = user["rol"]
            return redirect(url_for("dashboard"))
        else:
            flash("Credenciales incorrectas o usuario inactivo.", "danger")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("Sesión cerrada correctamente.", "info")
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_requerido()
def dashboard():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT COUNT(*) AS total FROM OrdenesProduccion WHERE estado IN ('Planeada', 'En proceso')")
    ordenes_activas = cursor.fetchone()["total"]
    cursor.execute("SELECT COUNT(*) AS total FROM Unidades WHERE estado = 'Liberada'")
    unidades_liberadas = cursor.fetchone()["total"]
    cursor.execute("SELECT COUNT(*) AS total FROM Unidades WHERE estado IN ('En retrabajo', 'En retención', 'Scrap')")
    unidades_rechazadas = cursor.fetchone()["total"]
    cursor.execute("SELECT COUNT(*) AS total FROM Cajas WHERE estado = 'Cerrada'")
    cajas_listas = cursor.fetchone()["total"]

    cursor.execute("""
        SELECT o.codigo_orden, c.nombre AS cliente, o.modelo, o.color, o.cantidad_objetivo, o.linea, o.estado,
               (SELECT COUNT(*) FROM Unidades u WHERE u.id_orden = o.id_orden) AS producidas
        FROM OrdenesProduccion o
        JOIN Clientes c ON o.id_cliente = c.id_cliente
        ORDER BY o.id_orden DESC LIMIT 10
    """)
    resumen_ordenes = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template("dashboard.html", ordenes_activas=ordenes_activas,
                           unidades_liberadas=unidades_liberadas, unidades_rechazadas=unidades_rechazadas,
                           cajas_listas=cajas_listas, resumen_ordenes=resumen_ordenes)

@app.route("/ordenes", methods=["GET", "POST"])
@login_requerido(["Líder de línea", "Subgerente de Producción", "Gerente de Producción", "Gerente de Planta"])
def ordenes():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    if request.method == "POST":
        accion = request.form.get("accion")
        if accion == "crear":
            codigo = request.form["codigo_orden"].strip().upper()
            id_cliente = request.form["id_cliente"]
            modelo = request.form["modelo"]
            color = request.form["color"]
            cantidad = int(request.form["cantidad_objetivo"])
            fecha = request.form["fecha_compromiso"]
            linea = request.form["linea"]

            if cantidad <= 0:
                flash("La cantidad objetivo debe ser mayor a 0.", "danger")
            else:
                try:
                    cursor.execute("""
                        INSERT INTO OrdenesProduccion (codigo_orden, id_cliente, modelo, color, cantidad_objetivo, fecha_compromiso, linea, estado)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, 'Planeada')
                    """, (codigo, id_cliente, modelo, color, cantidad, fecha, linea))
                    registrar_auditoria(cursor, session["id_usuario"], "OrdenesProduccion", cursor.lastrowid, "INSERT", "N/A", codigo, "Creación de orden")
                    conn.commit()
                    flash(f"Orden {codigo} registrada correctamente.", "success")
                except mysql.connector.Error:
                    flash(f"Error: el código de orden {codigo} ya existe.", "danger")
        elif accion == "cancelar":
            id_orden = request.form["id_orden"]
            motivo = request.form.get("motivo", "Cancelación operativa").strip()
            cursor.execute("UPDATE OrdenesProduccion SET estado = 'Cancelada' WHERE id_orden = %s", (id_orden,))
            registrar_auditoria(cursor, session["id_usuario"], "OrdenesProduccion", id_orden, "UPDATE", "Activa", "Cancelada", motivo)
            conn.commit()
            flash("Orden cancelada y registrada en auditoría.", "warning")

    cursor.execute("SELECT * FROM Clientes WHERE activo = 1 ORDER BY nombre")
    clientes = cursor.fetchall()
    cursor.execute("""
        SELECT o.*, c.nombre AS cliente,
               (SELECT COUNT(*) FROM Unidades u WHERE u.id_orden = o.id_orden) AS producidas
        FROM OrdenesProduccion o
        JOIN Clientes c ON o.id_cliente = c.id_cliente
        ORDER BY o.id_orden DESC LIMIT 30
    """)
    lista_ordenes = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template("ordenes.html", clientes=clientes, ordenes=lista_ordenes)
@app.route("/produccion", methods=["GET", "POST"])
@login_requerido(["Operador", "Líder de línea"])
def produccion():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    if request.method == "POST":
        serie = request.form["numero_serie"].strip().upper()
        id_orden = request.form["id_orden"]
        turno = request.form["turno"]
        resultado_prueba = request.form["resultado_prueba"]

        estado_inicial = "Pendiente Calidad" if resultado_prueba == "APROBADO" else "En retrabajo"
        try:
            cursor.execute("""
                INSERT INTO Unidades (numero_serie, id_orden, turno, fecha_ensamble, fecha_prueba, resultado_prueba, estado)
                VALUES (%s, %s, %s, NOW(), NOW(), %s, %s)
            """, (serie, id_orden, turno, resultado_prueba, estado_inicial))
            cursor.execute("UPDATE OrdenesProduccion SET estado = 'En proceso' WHERE id_orden = %s AND estado = 'Planeada'", (id_orden,))
            conn.commit()
            flash(f"Unidad {serie} registrada ({resultado_prueba}).", "success")
        except mysql.connector.Error:
            flash(f"Bloqueado (RN-03): El número de serie {serie} ya existe en el sistema.", "danger")

    cursor.execute("SELECT id_orden, codigo_orden, modelo, color, linea FROM OrdenesProduccion WHERE estado IN ('Planeada', 'En proceso')")
    ordenes_activas = cursor.fetchall()
    cursor.execute("""
        SELECT u.*, o.codigo_orden, o.modelo, o.color, o.linea
        FROM Unidades u JOIN OrdenesProduccion o ON u.id_orden = o.id_orden
        ORDER BY u.id_unidad DESC LIMIT 20
    """)
    ultimas_unidades = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template("produccion.html", ordenes=ordenes_activas, unidades=ultimas_unidades)

@app.route("/calidad", methods=["GET", "POST"])
@login_requerido(["Inspector de Calidad"])
def calidad():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    if request.method == "POST":
        id_unidad = request.form["id_unidad"]
        resultado = request.form["resultado"]
        categoria = request.form.get("categoria_defecto") or None
        descripcion = request.form.get("descripcion_defecto") or None
        disposicion = request.form["disposicion"]

        if resultado == "Aprobado":
            disposicion = "Liberar unidad"
            categoria = None
            descripcion = None
            nuevo_estado = "Liberada"
        else:
            mapa = {"Enviar a retrabajo": "En retrabajo", "Retener unidad": "En retención", "Enviar a scrap": "Scrap"}
            nuevo_estado = mapa.get(disposicion, "En retención")

        cursor.execute("""
            INSERT INTO InspeccionesCalidad (id_unidad, id_inspector, resultado, categoria_defecto, descripcion_defecto, disposicion)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (id_unidad, session["id_usuario"], resultado, categoria, descripcion, disposicion))
        cursor.execute("UPDATE Unidades SET estado = %s WHERE id_unidad = %s", (nuevo_estado, id_unidad))
        registrar_auditoria(cursor, session["id_usuario"], "Unidades", id_unidad, "UPDATE", "Inspección", nuevo_estado, f"Calidad: {disposicion}")
        conn.commit()
        flash(f"Inspección guardada. Estado de unidad actualizado a: {nuevo_estado}.", "success")

    cursor.execute("""
        SELECT u.id_unidad, u.numero_serie, u.estado, u.resultado_prueba, o.codigo_orden, o.modelo, o.color
        FROM Unidades u JOIN OrdenesProduccion o ON u.id_orden = o.id_orden
        WHERE u.estado IN ('Pendiente Calidad', 'Ensamblada', 'En retrabajo', 'En retención')
        ORDER BY u.id_unidad DESC LIMIT 30
    """)
    pendientes = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template("calidad.html", pendientes=pendientes)
@app.route("/empaque", methods=["GET", "POST"])
@login_requerido(["Almacén/Empaque", "Subgerente de Producción"])
def empaque():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    capacidades = {"NS-MINI": 12, "NS-SPORT": 8, "NS-PRO": 6, "NS-MAX": 4}

    if request.method == "POST":
        accion = request.form.get("accion")
        if accion == "crear_caja":
            codigo = request.form["codigo_caja"].strip().upper()
            id_cliente = request.form["id_cliente"]
            modelo = request.form["modelo"]
            cap = capacidades[modelo]
            try:
                cursor.execute("""
                    INSERT INTO Cajas (codigo_caja, id_cliente, modelo, capacidad, estado)
                    VALUES (%s, %s, %s, %s, 'Abierta')
                """, (codigo, id_cliente, modelo, cap))
                conn.commit()
                flash(f"Caja {codigo} ({modelo}, máx. {cap} pzas) creada.", "success")
            except mysql.connector.Error:
                flash(f"El código de caja {codigo} ya existe.", "danger")

        elif accion == "agregar_unidad":
            id_caja = request.form["id_caja"]
            serie = request.form["numero_serie"].strip().upper()

            cursor.execute("SELECT * FROM Cajas WHERE id_caja = %s", (id_caja,))
            caja = cursor.fetchone()
            cursor.execute("""
                SELECT u.*, o.modelo, o.color, o.id_cliente
                FROM Unidades u JOIN OrdenesProduccion o ON u.id_orden = o.id_orden
                WHERE u.numero_serie = %s
            """, (serie,))
            unidad = cursor.fetchone()

            if not caja or caja["estado"] not in ("Abierta", "Reabierta"):
                flash("Bloqueado (RN-06): Solo se pueden agregar unidades a cajas Abiertas o Reabiertas.", "danger")
            elif not unidad:
                flash(f"No se encontró el número de serie {serie}.", "danger")
            elif unidad["estado"] != "Liberada":
                flash(f"Bloqueado (RN-01/RN-02): La unidad {serie} está en estado '{unidad['estado']}'. Solo se empacan unidades LIBERADAS.", "danger")
            elif unidad["modelo"] != caja["modelo"]:
                flash(f"Bloqueado (RN-04): No se pueden mezclar modelos. Caja es {caja['modelo']} y unidad es {unidad['modelo']}.", "danger")
            else:
                cursor.execute("SELECT COUNT(*) AS cont FROM Unidades WHERE id_caja = %s", (id_caja,))
                actuales = cursor.fetchone()["cont"]
                if actuales >= caja["capacidad"]:
                    flash(f"Bloqueado (RN-05): La caja ya alcanzó su capacidad máxima ({caja['capacidad']} unidades).", "danger")
                else:
                    cursor.execute("UPDATE Unidades SET estado = 'Empacada', id_caja = %s WHERE id_unidad = %s", (id_caja, unidad["id_unidad"]))
                    conn.commit()
                    flash(f"Unidad {serie} empacada en {caja['codigo_caja']} ({actuales + 1}/{caja['capacidad']}).", "success")

        elif accion == "cerrar_caja":
            id_caja = request.form["id_caja"]
            cursor.execute("UPDATE Cajas SET estado = 'Cerrada', fecha_cierre = NOW(), id_usuario_cierre = %s WHERE id_caja = %s", (session["id_usuario"], id_caja))
            registrar_auditoria(cursor, session["id_usuario"], "Cajas", id_caja, "UPDATE", "Abierta", "Cerrada", "Cierre de caja en almacén")
            conn.commit()
            flash("Caja cerrada correctamente.", "info")

        elif accion == "reabrir_caja":
            id_caja = request.form["id_caja"]
            motivo = request.form.get("motivo", "").strip()
            if session["rol"] not in ("Subgerente de Producción", "Gerente de Producción", "Gerente de Planta", "Administrador"):
                flash("Bloqueado (RN-06): Solo un supervisor o administrador puede autorizar reabrir una caja cerrada.", "danger")
            elif not motivo:
                flash("Debes escribir el motivo obligatorio para reabrir la caja (RN-08).", "danger")
            else:
                cursor.execute("UPDATE Cajas SET estado = 'Reabierta', id_usuario_cierre = %s WHERE id_caja = %s", (session["id_usuario"], id_caja))
                registrar_auditoria(cursor, session["id_usuario"], "Cajas", id_caja, "UPDATE", "Cerrada", "Reabierta", motivo)
                conn.commit()
                flash("Caja reabierta con autorización y registrada en auditoría.", "warning")

    cursor.execute("SELECT * FROM Clientes WHERE activo = 1 ORDER BY nombre")
    clientes = cursor.fetchall()
    cursor.execute("""
        SELECT c.*, cl.nombre AS cliente,
               (SELECT COUNT(*) FROM Unidades u WHERE u.id_caja = c.id_caja) AS empacadas
        FROM Cajas c JOIN Clientes cl ON c.id_cliente = cl.id_cliente
        ORDER BY c.id_caja DESC LIMIT 25
    """)
    cajas = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template("empaque.html", clientes=clientes, cajas=cajas)
@app.route("/embarques", methods=["GET", "POST"])
@login_requerido(["Almacén/Empaque", "Gerente de Planta"])
def embarques():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    if request.method == "POST":
        accion = request.form.get("accion")
        if accion == "crear":
            ref = request.form["referencia"].strip().upper()
            id_cliente = request.form["id_cliente"]
            try:
                cursor.execute("""
                    INSERT INTO Embarques (referencia, id_cliente, estado, id_usuario_responsable)
                    VALUES (%s, %s, 'Preparación', %s)
                """, (ref, id_cliente, session["id_usuario"]))
                conn.commit()
                flash(f"Embarque {ref} creado.", "success")
            except mysql.connector.Error:
                flash(f"La referencia {ref} ya existe.", "danger")
        elif accion == "asignar_caja":
            id_embarque = request.form["id_embarque"]
            id_caja = request.form["id_caja"]
            cursor.execute("SELECT * FROM Embarques WHERE id_embarque = %s", (id_embarque,))
            emb = cursor.fetchone()
            cursor.execute("SELECT * FROM Cajas WHERE id_caja = %s", (id_caja,))
            caja = cursor.fetchone()

            if not caja or caja["estado"] != "Cerrada":
                flash("Bloqueado (RN-07): Solo se pueden embarcar cajas en estado CERRADA.", "danger")
            elif caja["id_cliente"] != emb["id_cliente"]:
                flash("Bloqueado (RN-07): La caja pertenece a otro cliente distinto al del embarque.", "danger")
            else:
                cursor.execute("UPDATE Cajas SET estado = 'Embarcada', id_embarque = %s WHERE id_caja = %s", (id_embarque, id_caja))
                conn.commit()
                flash(f"Caja {caja['codigo_caja']} asignada al embarque {emb['referencia']}.", "success")
        elif accion == "enviar":
            id_embarque = request.form["id_embarque"]
            cursor.execute("UPDATE Embarques SET estado = 'Enviado', fecha_salida = NOW() WHERE id_embarque = %s", (id_embarque,))
            registrar_auditoria(cursor, session["id_usuario"], "Embarques", id_embarque, "UPDATE", "Preparación", "Enviado", "Salida de embarque de planta")
            conn.commit()
            flash("Embarque marcado como ENVIADO.", "info")

    cursor.execute("SELECT * FROM Clientes WHERE activo = 1 ORDER BY nombre")
    clientes = cursor.fetchall()
    cursor.execute("""
        SELECT e.*, cl.nombre AS cliente,
               (SELECT COUNT(*) FROM Cajas c WHERE c.id_embarque = e.id_embarque) AS total_cajas
        FROM Embarques e JOIN Clientes cl ON e.id_cliente = cl.id_cliente
        ORDER BY e.id_embarque DESC LIMIT 20
    """)
    lista_embarques = cursor.fetchall()
    cursor.execute("""
        SELECT c.*, cl.nombre AS cliente
        FROM Cajas c JOIN Clientes cl ON c.id_cliente = cl.id_cliente
        WHERE c.estado = 'Cerrada' AND c.id_embarque IS NULL
    """)
    cajas_cerradas = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template("embarques.html", clientes=clientes, embarques=lista_embarques, cajas_cerradas=cajas_cerradas)

@app.route("/trazabilidad", methods=["GET", "POST"])
@login_requerido()
def trazabilidad():
    unidad = None
    inspecciones = []
    busqueda = request.args.get("serie", "").strip().upper()
    if busqueda:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT u.*, o.codigo_orden, o.modelo, o.color, o.linea,
                   cl.nombre AS cliente, c.codigo_caja, c.estado AS estado_caja,
                   e.referencia AS embarque, e.estado AS estado_embarque
            FROM Unidades u
            JOIN OrdenesProduccion o ON u.id_orden = o.id_orden
            JOIN Clientes cl ON o.id_cliente = cl.id_cliente
            LEFT JOIN Cajas c ON u.id_caja = c.id_caja
            LEFT JOIN Embarques e ON c.id_embarque = e.id_embarque
            WHERE u.numero_serie = %s
        """, (busqueda,))
        unidad = cursor.fetchone()
        if unidad:
            cursor.execute("""
                SELECT i.*, usr.nombre AS inspector
                FROM InspeccionesCalidad i
                JOIN Usuarios usr ON i.id_inspector = usr.id_usuario
                WHERE i.id_unidad = %s ORDER BY i.fecha_inspeccion DESC
            """, (unidad["id_unidad"],))
            inspecciones = cursor.fetchall()
        else:
            flash(f"No se encontró ningún registro para el número de serie '{busqueda}'.", "warning")
        cursor.close()
        conn.close()
    return render_template("trazabilidad.html", unidad=unidad, inspecciones=inspecciones, busqueda=busqueda)

@app.route("/cierres", methods=["GET", "POST"])
@login_requerido(["Líder de línea", "Subgerente de Producción", "Gerente de Producción", "Gerente de Planta"])
def cierres():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    if request.method == "POST":
        fecha = request.form["fecha_cierre"]
        turno = request.form["turno"]
        linea = request.form["linea"]
        obs = request.form.get("observaciones", "").strip()

        cursor.execute("""
            SELECT COUNT(*) AS prod,
                   SUM(CASE WHEN u.estado IN ('Liberada', 'Empacada') THEN 1 ELSE 0 END) AS aprob,
                   SUM(CASE WHEN u.estado IN ('En retrabajo', 'En retención', 'Scrap') THEN 1 ELSE 0 END) AS rech
            FROM Unidades u JOIN OrdenesProduccion o ON u.id_orden = o.id_orden
            WHERE DATE(u.fecha_ensamble) = %s AND u.turno = %s AND o.linea = %s
        """, (fecha, turno, linea))
        totales = cursor.fetchone()
        prod = totales["prod"] or 0
        aprob = totales["aprob"] or 0
        rech = totales["rech"] or 0

        cursor.execute("""
            INSERT INTO CierresTurno (fecha_cierre, turno, linea, total_producido, total_aprobado, total_rechazado, observaciones, id_lider)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """, (fecha, turno, linea, prod, aprob, rech, obs, session["id_usuario"]))
        registrar_auditoria(cursor, session["id_usuario"], "CierresTurno", cursor.lastrowid, "INSERT", "N/A", f"{fecha} {turno} {linea}", "Cierre de turno generado")
        conn.commit()
        flash(f"Cierre registrado automáticamente: {prod} producidas, {aprob} aprobadas, {rech} rechazadas.", "success")

    cursor.execute("""
        SELECT ct.*, u.nombre AS lider
        FROM CierresTurno ct JOIN Usuarios u ON ct.id_lider = u.id_usuario
        ORDER BY ct.id_cierre DESC LIMIT 20
    """)
    lista_cierres = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template("cierres.html", cierres=lista_cierres)

@app.route("/auditoria")
@login_requerido(["Subgerente de Producción", "Gerente de Producción", "Gerente de Planta"])
def auditoria():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT a.*, u.nombre AS usuario, u.rol
        FROM Auditoria a JOIN Usuarios u ON a.id_usuario = u.id_usuario
        ORDER BY a.id_auditoria DESC LIMIT 50
    """)
    logs = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template("auditoria.html", logs=logs)

if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
