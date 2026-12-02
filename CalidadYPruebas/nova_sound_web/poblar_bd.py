import mysql.connector
import hashlib
import random
from datetime import datetime, timedelta

# 1. Conexión a tu MySQL local
conn = mysql.connector.connect(
    host="localhost",
    user="root",
    password="Rayados_100",  # <--- PON AQUÍ TU CONTRASEÑA DE MYSQL
    database="nova_sound"
)
cursor = conn.cursor()

# Limpiar tablas por si lo ejecutas más de una vez
cursor.execute("SET FOREIGN_KEY_CHECKS = 0;")
tablas = ["Auditoria", "CierresTurno", "InspeccionesCalidad", "Unidades", "Cajas", "Embarques", "OrdenesProduccion", "Clientes", "Usuarios"]
for t in tablas:
    cursor.execute(f"TRUNCATE TABLE {t};")
cursor.execute("SET FOREIGN_KEY_CHECKS = 1;")

# 2. Insertar 55 Usuarios (Contraseña para todos: "123456")
roles = [
    "Operador", "Líder de línea", "Inspector de Calidad", "Almacén/Empaque",
    "Subgerente de Producción", "Gerente de Producción", "Gerente de Planta", "Administrador"
]
pass_hash = hashlib.sha256("123456".encode()).hexdigest()

for i in range(1, 56):
    rol = roles[(i - 1) % len(roles)]
    cursor.execute(
        "INSERT INTO Usuarios (nombre, correo, password_hash, rol, activo) VALUES (%s, %s, %s, %s, %s)",
        (f"Usuario {i:02d}", f"usuario{i:02d}@novasound.com", pass_hash, rol, 1)
    )

# 3. Insertar 55 Clientes
tipos_cliente = ["Mayoreo", "Distribuidor", "Especial"]
for i in range(1, 56):
    cursor.execute(
        "INSERT INTO Clientes (nombre, tipo_cliente, permite_mezcla_colores, requiere_etiqueta_especial, activo) VALUES (%s, %s, %s, %s, %s)",
        (f"Cliente Comercial {i:02d}", random.choice(tipos_cliente), random.choice([0, 1]), random.choice([0, 1]), 1)
    )

# 4. Insertar 55 Órdenes de Producción
modelos = ["NS-MINI", "NS-SPORT", "NS-PRO", "NS-MAX"]
colores = ["Negro", "Azul", "Rojo", "Blanco", "Gris"]
lineas = ["Línea 1", "Línea 2", "Línea 3"]
estados_orden = ["Planeada", "En proceso", "Completada", "Cancelada"]

for i in range(1, 56):
    fecha_comp = (datetime.now() + timedelta(days=random.randint(1, 30))).strftime('%Y-%m-%d')
    cursor.execute(
        """INSERT INTO OrdenesProduccion 
           (codigo_orden, id_cliente, modelo, color, cantidad_objetivo, fecha_compromiso, linea, estado) 
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
        (f"OP-{i:04d}", random.randint(1, 55), random.choice(modelos), random.choice(colores),
         random.randint(60, 200), fecha_comp, random.choice(lineas), random.choice(estados_orden))
    )

# 5. Insertar 55 Embarques
estados_emb = ["Preparación", "Listo", "Enviado", "Entregado"]
for i in range(1, 56):
    est = random.choice(estados_emb)
    f_prep = datetime.now() - timedelta(days=random.randint(1, 15))
    f_sal = (f_prep + timedelta(days=1)) if est in ["Enviado", "Entregado"] else None
    cursor.execute(
        """INSERT INTO Embarques (referencia, id_cliente, fecha_preparacion, fecha_salida, estado, id_usuario_responsable)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (f"EMB-{i:04d}", random.randint(1, 55), f_prep, f_sal, est, random.randint(1, 55))
    )

# 6. Insertar 60 Cajas (respetando capacidades RN-05)
capacidades = {"NS-MINI": 12, "NS-SPORT": 8, "NS-PRO": 6, "NS-MAX": 4}
estados_caja = ["Abierta", "Cerrada", "Reabierta", "Embarcada"]

for i in range(1, 61):
    mod = random.choice(modelos)
    est = random.choice(estados_caja)
    f_crea = datetime.now() - timedelta(days=random.randint(1, 10))
    f_cierre = (f_crea + timedelta(hours=4)) if est != "Abierta" else None
    id_usr = random.randint(1, 55) if est != "Abierta" else None
    id_emb = random.randint(1, 55) if est == "Embarcada" else None
    cursor.execute(
        """INSERT INTO Cajas (codigo_caja, id_cliente, modelo, capacidad, estado, fecha_creacion, fecha_cierre, id_usuario_cierre, id_embarque)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
        (f"CAJA-{i:04d}", random.randint(1, 55), mod, capacidades[mod], est, f_crea, f_cierre, id_usr, id_emb)
    )

# 7. Insertar 120 Unidades y sus 120 Inspecciones de Calidad
turnos = ["Turno 1", "Turno 2", "Tiempo extra"]
defectos = [
    ("Apariencia", "Rayón en carcasa o malla mal ensamblada", "Enviar a scrap"),
    ("Funcional", "Falla en emparejamiento Bluetooth o audio bajo", "Enviar a retrabajo"),
    ("Identificación", "Etiqueta de serie ilegible o despegada", "Retener unidad"),
    ("Empaque", "Falta cable de carga o manual", "Enviar a retrabajo")
]

for i in range(1, 121):
    f_ens = datetime.now() - timedelta(hours=random.randint(5, 200))
    f_pru = f_ens + timedelta(minutes=15)
    aprobada = random.random() > 0.25  # 75% aprobadas, 25% rechazadas
    
    if aprobada:
        res_prueba = "APROBADO"
        est_unidad = "Empacada" if i <= 80 else "Liberada"
        id_caja = ((i - 1) % 60) + 1 if est_unidad == "Empacada" else None
        res_insp = "Aprobado"
        cat_def, desc_def, disp = None, None, "Liberar unidad"
    else:
        res_prueba = "NO APROBADO"
        cat_def, desc_def, disp = random.choice(defectos)
        mapa_estado = {"Enviar a retrabajo": "En retrabajo", "Retener unidad": "En retención", "Enviar a scrap": "Scrap"}
        est_unidad = mapa_estado[disp]
        id_caja = None
        res_insp = "Rechazado"

    cursor.execute(
        """INSERT INTO Unidades (numero_serie, id_orden, turno, fecha_ensamble, fecha_prueba, resultado_prueba, estado, id_caja)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
        (f"SN-NOVA-{i:06d}", random.randint(1, 55), random.choice(turnos), f_ens, f_pru, res_prueba, est_unidad, id_caja)
    )
    id_unidad = cursor.lastrowid

    cursor.execute(
        """INSERT INTO InspeccionesCalidad (id_unidad, id_inspector, fecha_inspeccion, resultado, categoria_defecto, descripcion_defecto, disposicion)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (id_unidad, random.randint(1, 55), f_pru + timedelta(minutes=10), res_insp, cat_def, desc_def, disp)
    )

# 8. Insertar 60 Cierres de Turno
for i in range(1, 61):
    f_cierre = (datetime.now() - timedelta(days=i % 30)).strftime('%Y-%m-%d')
    prod = random.randint(220, 350)
    rech = random.randint(2, 18)
    aprob = prod - rech
    cursor.execute(
        """INSERT INTO CierresTurno (fecha_cierre, turno, linea, total_producido, total_aprobado, total_rechazado, observaciones, id_lider)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
        (f_cierre, random.choice(turnos), random.choice(lineas), prod, aprob, rech, f"Cierre normal de operación #{i}", random.randint(1, 55))
    )

# 9. Insertar 60 Registros de Auditoría
acciones = ["INSERT", "UPDATE"]
tablas_aud = ["OrdenesProduccion", "Cajas", "InspeccionesCalidad", "Embarques", "Usuarios"]
for i in range(1, 61):
    cursor.execute(
        """INSERT INTO Auditoria (id_usuario, tabla_afectada, id_registro, accion, valor_anterior, valor_nuevo, motivo)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (random.randint(1, 55), random.choice(tablas_aud), random.randint(1, 50), random.choice(acciones),
         "Estado anterior", "Estado actualizado", f"Ajuste operativo autorizado #{i}")
    )

conn.commit()
cursor.close()
conn.close()
print("¡Base de datos NOVA SOUND poblada con éxito (más de 50 registros por tabla)!")
