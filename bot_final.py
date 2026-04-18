import os
import json
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ConversationHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

# Estados de conversación
WAITING_AMOUNT = 1
WAITING_CATEGORY = 2
WAITING_SUBCATEGORY = 3

# Archivo de datos
DATA_FILE = "finanzas_sistema.json"

# Configuración financiera
CONFIG = {
    "ingreso_mensual": 3_300_000,
    "creditos_automaticos": 842_000,
    "ingreso_disponible": 2_458_000,
    "objetivo_ahorro_mensual": 1_000_000,
    "gasto_objetivo_min": 1_500_000,
    "gasto_objetivo_max": 1_600_000,
    "limite_semanal": 220_000,
    "fecha_inicio_ciclo": "2024-04-24",
}

# Presupuesto base semanal
PRESUPUESTO_SEMANAL = {
    "supermercado": 80_000,
    "carniceria": 60_000,
    "nafta": 80_000,
}

# Presupuesto base mensual
PRESUPUESTO_MENSUAL = {
    "supermercado": 320_000,
    "carniceria": 240_000,
    "nafta": 320_000,
    "servicios": 297_000,
    "seguro": 75_000,
    "mutual": 179_000,
    "farmacia": 80_000,
    "apps": 32_000,
}

# Categorías y subcategorías
CATEGORIAS = {
    "🛒 Supermercado": "supermercado",
    "🥩 Carnicería": "carniceria",
    "⛽ Nafta": "nafta",
    "💡 Servicios": "servicios",
    "🏥 Farmacia": "farmacia",
    "📱 Apps": "apps",
    "💳 Compromisos": "compromisos",
    "📦 Otros": "otros",
}

SUBCATEGORIAS = {
    "nafta": {
        "🚗 Auto Blanco": "auto_blanco",
        "🏎️ Auto Negro": "auto_negro",
    }
}

# Cargar o crear datos
def cargar_datos():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r") as f:
            return json.load(f)
    return {
        "gastos": [],
        "ciclo_inicio": CONFIG["fecha_inicio_ciclo"],
        "usuarios": {
            "manuel": {"nombre": "Manuel"},
            "dolores": {"nombre": "Dolores"},
            "paloma": {"nombre": "Paloma"},
        },
        "configuracion": {},
    }

# Guardar datos
def guardar_datos(datos):
    with open(DATA_FILE, "w") as f:
        json.dump(datos, f, indent=2, ensure_ascii=False)

# Obtener nombre de usuario
def obtener_nombre_usuario(update: Update):
    user = update.effective_user
    return user.first_name or user.username or str(user.id)

# Calcular semana actual
def obtener_semana_actual(fecha_referencia=None):
    if fecha_referencia is None:
        fecha_referencia = datetime.now()
    
    fecha_inicio_ciclo = datetime.strptime(CONFIG["fecha_inicio_ciclo"], "%Y-%m-%d")
    dias_desde_inicio = (fecha_referencia.date() - fecha_inicio_ciclo.date()).days
    
    if dias_desde_inicio < 0:
        return None, None
    
    semana = (dias_desde_inicio // 7) + 1
    inicio_semana = fecha_inicio_ciclo + timedelta(days=(semana - 1) * 7)
    fin_semana = inicio_semana + timedelta(days=6)
    
    return semana, (inicio_semana, fin_semana)

# Obtener gastos de la semana
def obtener_gastos_semana(datos, semana_num):
    _, (fecha_inicio, fecha_fin) = obtener_semana_actual()
    
    if fecha_inicio is None:
        return []
    
    gastos = [
        g for g in datos["gastos"]
        if fecha_inicio.date() <= datetime.fromisoformat(g["fecha"]).date() <= fecha_fin.date()
    ]
    return gastos

# Calcular totales por categoría
def calcular_totales_categoria(gastos):
    totales = {}
    for gasto in gastos:
        cat = gasto["categoria"]
        totales[cat] = totales.get(cat, 0) + gasto["monto"]
    return totales

# Verificar alertas
def verificar_alertas(gastos_semana, totales_categoria):
    alertas = []
    
    total_semanal = sum(totales_categoria.values())
    
    for cat, monto in totales_categoria.items():
        if cat in PRESUPUESTO_SEMANAL:
            if monto > PRESUPUESTO_SEMANAL[cat]:
                diferencia = monto - PRESUPUESTO_SEMANAL[cat]
                alertas.append(f"⚠️ {cat.upper()}: Excedido por ${diferencia:,.0f}")
    
    if total_semanal > CONFIG["limite_semanal"]:
        diferencia = total_semanal - CONFIG["limite_semanal"]
        alertas.append(f"🚨 TOTAL SEMANAL: Excedido por ${diferencia:,.0f}")
    
    return alertas

# Calcular proyección mensual
def calcular_proyeccion_mensual(datos):
    fecha_inicio_ciclo = datetime.strptime(CONFIG["fecha_inicio_ciclo"], "%Y-%m-%d")
    hoy = datetime.now()
    
    gastos_totales = sum(g["monto"] for g in datos["gastos"])
    
    dias_transcurridos = (hoy.date() - fecha_inicio_ciclo.date()).days + 1
    dias_totales = 30
    
    if dias_transcurridos > 0:
        proyeccion = (gastos_totales / dias_transcurridos) * dias_totales
    else:
        proyeccion = 0
    
    ahorro_proyectado = CONFIG["ingreso_disponible"] - proyeccion
    
    return {
        "gasto_actual": gastos_totales,
        "gasto_proyectado": proyeccion,
        "ahorro_proyectado": ahorro_proyectado,
        "dias_transcurridos": dias_transcurridos,
    }

# Generar recomendaciones
def generar_recomendaciones(datos, proy):
    recomendaciones = []
    
    gasto_proyectado = proy['gasto_proyectado']
    ahorro_proyectado = proy['ahorro_proyectado']
    
    if gasto_proyectado <= CONFIG['gasto_objetivo_max']:
        recomendaciones.append("✅ Excelente: Gastos dentro del objetivo")
    elif gasto_proyectado <= CONFIG['gasto_objetivo_max'] + 200_000:
        recomendaciones.append("⚠️ Moderado: Gastos ligeramente sobre el objetivo")
    else:
        recomendaciones.append("🚨 Crítico: Gastos significativamente sobre el objetivo")
    
    if ahorro_proyectado >= CONFIG['objetivo_ahorro_mensual']:
        recomendaciones.append("💰 Ahorro: Objetivo de ahorro alcanzable")
        accion = "MANTENER el ritmo actual de gasto"
    elif ahorro_proyectado >= CONFIG['objetivo_ahorro_mensual'] * 0.8:
        recomendaciones.append("⚠️ Ahorro: Riesgo de no alcanzar objetivo")
        accion = "REDUCIR gastos en categorías opcionales para alcanzar ahorro"
    else:
        recomendaciones.append("🚨 Ahorro: Crítico, no alcanzará objetivo")
        accion = "REDUCIR inmediatamente gastos en supermercado y servicios"
    
    return recomendaciones, accion

# Generar resumen mensual
def generar_resumen_mensual_completo(datos):
    proy = calcular_proyeccion_mensual(datos)
    recomendaciones, accion_principal = generar_recomendaciones(datos, proy)
    
    hoy = datetime.now()
    gastos_mes = [g for g in datos["gastos"]]
    totales_mes = calcular_totales_categoria(gastos_mes)
    
    mensaje = "📊 RESUMEN MENSUAL - CIERRE DE CICLO\n"
    mensaje += "=" * 60 + "\n\n"
    
    fecha_fin = hoy.strftime("%d/%m/%Y")
    mensaje += f"📅 Período: {CONFIG['fecha_inicio_ciclo']} al {fecha_fin}\n"
    mensaje += f"⏰ Días: {proy['dias_transcurridos']}/30\n\n"
    
    mensaje += "📈 RESULTADOS DEL MES:\n"
    mensaje += "-" * 60 + "\n"
    mensaje += f"💵 Gasto Total: ${proy['gasto_actual']:,.0f}\n"
    mensaje += f"💰 Ingreso Disponible: ${CONFIG['ingreso_disponible']:,.0f}\n"
    mensaje += f"🎯 Ahorro Logrado: ${proy['ahorro_proyectado']:,.0f}\n\n"
    
    mensaje += "📊 PROGRESO VS OBJETIVOS:\n"
    mensaje += "-" * 60 + "\n"
    
    diferencia_gasto = proy['gasto_actual'] - CONFIG['gasto_objetivo_max']
    if diferencia_gasto > 0:
        mensaje += f"❌ Gasto: ${proy['gasto_actual']:,.0f} (SUPERADO por ${diferencia_gasto:,.0f})\n"
    else:
        diferencia_positiva = CONFIG['gasto_objetivo_max'] - proy['gasto_actual']
        mensaje += f"✅ Gasto: ${proy['gasto_actual']:,.0f} (Bajo por ${diferencia_positiva:,.0f})\n"
    
    diferencia_ahorro = proy['ahorro_proyectado'] - CONFIG['objetivo_ahorro_mensual']
    if diferencia_ahorro >= 0:
        mensaje += f"✅ Ahorro: ${proy['ahorro_proyectado']:,.0f} (Objetivo ALCANZADO)\n\n"
    else:
        diferencia_negativa = CONFIG['objetivo_ahorro_mensual'] - proy['ahorro_proyectado']
        mensaje += f"❌ Ahorro: ${proy['ahorro_proyectado']:,.0f} (Faltó ${diferencia_negativa:,.0f})\n\n"
    
    mensaje += "📂 GASTO POR CATEGORÍA:\n"
    mensaje += "-" * 60 + "\n"
    for cat in sorted(totales_mes.keys()):
        monto = totales_mes[cat]
        porcentaje = (monto / proy['gasto_actual'] * 100) if proy['gasto_actual'] > 0 else 0
        mensaje += f"{cat}: ${monto:,.0f} ({porcentaje:.1f}%)\n"
    
    mensaje += "\n"
    
    mensaje += "💡 RECOMENDACIONES ACCIONABLES:\n"
    mensaje += "-" * 60 + "\n"
    for rec in recomendaciones:
        mensaje += f"{rec}\n"
    
    mensaje += f"\n🎯 ACCIÓN PRINCIPAL:\n"
    mensaje += f"→ {accion_principal}\n\n"
    
    mensaje += "🔮 PROYECCIÓN PARA EL PRÓXIMO CICLO:\n"
    mensaje += "-" * 60 + "\n"
    
    if proy['gasto_actual'] > CONFIG['gasto_objetivo_max']:
        mensaje += f"⚠️ Si mantienen el ritmo actual:\n"
        mensaje += f"   • Gastos proyectados: ${proy['gasto_proyectado']:,.0f}\n"
        mensaje += f"   • Ahorro proyectado: ${proy['ahorro_proyectado']:,.0f}\n"
        mensaje += f"   • Necesitan reducir ${abs(proy['ahorro_proyectado'] - CONFIG['objetivo_ahorro_mensual']):,.0f} en gastos\n"
    else:
        mensaje += f"✅ Si mantienen el ritmo actual:\n"
        mensaje += f"   • Gastos proyectados: ${proy['gasto_proyectado']:,.0f}\n"
        mensaje += f"   • Ahorro proyectado: ${proy['ahorro_proyectado']:,.0f}\n"
        mensaje += f"   • Tendencia: POSITIVA para el próximo ciclo\n"
    
    mensaje += "\n" + "=" * 60 + "\n"
    mensaje += "📌 Próximo ciclo inicia el 24 de este mes a las 00:00\n"
    
    return mensaje

# Comando: /start
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    usuario = obtener_nombre_usuario(update)
    
    mensaje = f"""
👋 ¡Bienvenido {usuario}!

Soy tu bot de control de finanzas familiares avanzado.

📊 SISTEMA DE CONTROL:
✅ Registro de gastos diarios
📈 Control semanal y mensual
💰 Proyecciones de gasto y ahorro
🚨 Alertas automáticas
📋 Reportes detallados

💡 Usa /ayuda para ver todos los comandos disponibles
    """
    
    await update.message.reply_text(mensaje)

# Comando: /registrar_gasto
async def registrar_gasto(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "💵 ¿Cuál es el monto del gasto?\n\n"
        "(Escribe el número, ej: 45000)"
    )
    return WAITING_AMOUNT

async def recibir_monto(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        monto = float(update.message.text.replace(".", "").replace(",", ""))
        if monto <= 0:
            await update.message.reply_text("El monto debe ser mayor a 0")
            return WAITING_AMOUNT
        
        context.user_data["monto"] = monto
        
        keyboard = [
            [InlineKeyboardButton(cat, callback_data=cat_key)]
            for cat, cat_key in CATEGORIAS.items()
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await update.message.reply_text(
            "📂 Selecciona la categoría:",
            reply_markup=reply_markup
        )
        return WAITING_CATEGORY
    except ValueError:
        await update.message.reply_text("Por favor ingresa un número válido")
        return WAITING_AMOUNT

async def recibir_categoria(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    categoria = query.data
    context.user_data["categoria"] = categoria
    
    if categoria in SUBCATEGORIAS:
        keyboard = [
            [InlineKeyboardButton(sub, callback_data=sub_key)]
            for sub, sub_key in SUBCATEGORIAS[categoria].items()
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            "🔍 Selecciona subcategoría:",
            reply_markup=reply_markup
        )
        return WAITING_SUBCATEGORY
    else:
        await guardar_gasto_directo(query, context)
        return ConversationHandler.END

async def recibir_subcategoria(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    context.user_data["subcategoria"] = query.data
    
    await guardar_gasto_directo(query, context)
    return ConversationHandler.END

async def guardar_gasto_directo(query, context):
    monto = context.user_data.get("monto", 0)
    categoria = context.user_data.get("categoria", "otros")
    subcategoria = context.user_data.get("subcategoria", None)
    usuario = query.from_user.first_name or query.from_user.username
    
    datos = cargar_datos()
    
    gasto = {
        "usuario": usuario,
        "monto": monto,
        "categoria": categoria,
        "subcategoria": subcategoria,
        "fecha": datetime.now().isoformat(),
    }
    
    datos["gastos"].append(gasto)
    guardar_datos(datos)
    
    semana, (fecha_inicio, fecha_fin) = obtener_semana_actual()
    
    mensaje = (
        f"✅ Gasto registrado:\n\n"
        f"💵 Monto: ${monto:,.0f}\n"
        f"📂 Categoría: {categoria}"
    )
    
    if subcategoria:
        mensaje += f"\n🔍 Subcategoría: {subcategoria}"
    
    mensaje += f"\n👤 Registrado por: {usuario}\n"
    mensaje += f"📅 Fecha: {datetime.now().strftime('%d/%m/%Y %H:%M')}"
    
    await query.edit_message_text(mensaje)
    
    await mostrar_estado_semana(query, datos)

async def mostrar_estado_semana(query, datos):
    semana, (fecha_inicio, fecha_fin) = obtener_semana_actual()
    
    if semana is None:
        return
    
    gastos_semana = obtener_gastos_semana(datos, semana)
    totales = calcular_totales_categoria(gastos_semana)
    
    total_semanal = sum(totales.values())
    restante_semanal = CONFIG["limite_semanal"] - total_semanal
    
    estado = f"\n\n📊 ESTADO SEMANA {semana}\n"
    estado += "=" * 45 + "\n"
    
    for cat in PRESUPUESTO_SEMANAL.keys():
        gasto = totales.get(cat, 0)
        presupuesto = PRESUPUESTO_SEMANAL[cat]
        restante = presupuesto - gasto
        
        if gasto > presupuesto:
            emoji = "🚨"
        elif restante < presupuesto * 0.2:
            emoji = "⚠️"
        else:
            emoji = "✅"
        
        estado += f"{emoji} {cat.upper()}\n"
        estado += f"  Gastado: ${gasto:,.0f} / ${presupuesto:,.0f}\n"
        estado += f"  Restante: ${restante:,.0f}\n"
    
    estado += "\n" + "=" * 45 + "\n"
    estado += f"💰 TOTAL: ${total_semanal:,.0f} / ${CONFIG['limite_semanal']:,.0f}\n"
    estado += f"📈 Restante: ${restante_semanal:,.0f}\n"
    
    alertas = verificar_alertas(gastos_semana, totales)
    if alertas:
        estado += "\n" + "⚠️ ALERTAS:\n"
        for alerta in alertas:
            estado += f"{alerta}\n"
    
    await query.message.reply_text(estado)

# Comando: /estado_semana
async def estado_semana(update: Update, context: ContextTypes.DEFAULT_TYPE):
    datos = cargar_datos()
    semana, (fecha_inicio, fecha_fin) = obtener_semana_actual()
    
    if semana is None:
        await update.message.reply_text("El ciclo aún no ha comenzado")
        return
    
    gastos_semana = obtener_gastos_semana(datos, semana)
    totales = calcular_totales_categoria(gastos_semana)
    
    total_semanal = sum(totales.values())
    restante_semanal = CONFIG["limite_semanal"] - total_semanal
    
    estado = f"📊 ESTADO SEMANA {semana}\n"
    estado += f"({fecha_inicio.strftime('%d/%m')} - {fecha_fin.strftime('%d/%m/%Y')})\n"
    estado += "=" * 50 + "\n\n"
    
    for cat in PRESUPUESTO_SEMANAL.keys():
        gasto = totales.get(cat, 0)
        presupuesto = PRESUPUESTO_SEMANAL[cat]
        restante = presupuesto - gasto
        porcentaje = (gasto / presupuesto * 100) if presupuesto > 0 else 0
        
        if gasto > presupuesto:
            emoji = "🚨"
        elif porcentaje > 80:
            emoji = "⚠️"
        else:
            emoji = "✅"
        
        estado += f"{emoji} {cat.upper()}\n"
        estado += f"   Gastado: ${gasto:,.0f} / ${presupuesto:,.0f} ({porcentaje:.1f}%)\n"
        estado += f"   Restante: ${restante:,.0f}\n\n"
    
    estado += "=" * 50 + "\n"
    estado += f"💰 TOTAL SEMANAL: ${total_semanal:,.0f} / ${CONFIG['limite_semanal']:,.0f}\n"
    estado += f"📈 Restante: ${restante_semanal:,.0f}\n"
    
    alertas = verificar_alertas(gastos_semana, totales)
    if alertas:
        estado += "\n⚠️ ALERTAS:\n"
        for alerta in alertas:
            estado += f"{alerta}\n"
    
    await update.message.reply_text(estado)

# Comando: /proyeccion
async def proyeccion(update: Update, context: ContextTypes.DEFAULT_TYPE):
    datos = cargar_datos()
    proy = calcular_proyeccion_mensual(datos)
    
    mensaje = "📈 PROYECCIÓN MENSUAL\n"
    mensaje += "=" * 50 + "\n\n"
    mensaje += f"📅 Días transcurridos: {proy['dias_transcurridos']}/30\n\n"
    
    mensaje += f"💵 Gasto actual: ${proy['gasto_actual']:,.0f}\n"
    mensaje += f"📊 Gasto proyectado: ${proy['gasto_proyectado']:,.0f}\n"
    
    diferencia_gasto = proy['gasto_proyectado'] - CONFIG['gasto_objetivo_max']
    if proy['gasto_proyectado'] > CONFIG['gasto_objetivo_max']:
        mensaje += f"🚨 Exceso proyectado: ${diferencia_gasto:,.0f}\n\n"
    else:
        mensaje += f"✅ Dentro del objetivo\n\n"
    
    mensaje += f"💰 Ahorro proyectado: ${proy['ahorro_proyectado']:,.0f}\n"
    mensaje += f"🎯 Objetivo de ahorro: ${CONFIG['objetivo_ahorro_mensual']:,.0f}\n"
    
    if proy['ahorro_proyectado'] >= CONFIG['objetivo_ahorro_mensual']:
        mensaje += f"✅ AHORRO OBJETIVO: ALCANZADO\n"
    else:
        diferencia_ahorro = CONFIG['objetivo_ahorro_mensual'] - proy['ahorro_proyectado']
        mensaje += f"⚠️ Falta ahorrar: ${diferencia_ahorro:,.0f}\n"
    
    await update.message.reply_text(mensaje)

# Comando: /resumen
async def resumen(update: Update, context: ContextTypes.DEFAULT_TYPE):
    datos = cargar_datos()
    proy = calcular_proyeccion_mensual(datos)
    
    semana, (fecha_inicio, fecha_fin) = obtener_semana_actual()
    gastos_semana = obtener_gastos_semana(datos, semana) if semana else []
    totales = calcular_totales_categoria(gastos_semana)
    total_semanal = sum(totales.values())
    
    mensaje = "📋 RESUMEN GENERAL\n"
    mensaje += "=" * 50 + "\n\n"
    
    mensaje += "💰 INGRESOS:\n"
    mensaje += f"   Ingreso disponible: ${CONFIG['ingreso_disponible']:,.0f}\n\n"
    
    mensaje += f"📊 SEMANA {semana}:\n"
    mensaje += f"   Gastado: ${total_semanal:,.0f} / ${CONFIG['limite_semanal']:,.0f}\n"
    mensaje += f"   Restante: ${CONFIG['limite_semanal'] - total_semanal:,.0f}\n\n"
    
    mensaje += "📈 PROYECCIÓN MENSUAL:\n"
    mensaje += f"   Gasto proyectado: ${proy['gasto_proyectado']:,.0f}\n"
    mensaje += f"   Rango objetivo: ${CONFIG['gasto_objetivo_min']:,.0f} - ${CONFIG['gasto_objetivo_max']:,.0f}\n"
    mensaje += f"   Ahorro proyectado: ${proy['ahorro_proyectado']:,.0f}\n"
    mensaje += f"   Objetivo de ahorro: ${CONFIG['objetivo_ahorro_mensual']:,.0f}\n\n"
    
    if proy['ahorro_proyectado'] >= CONFIG['objetivo_ahorro_mensual']:
        mensaje += "✅ ESTADO: EN OBJETIVO\n"
    else:
        mensaje += "⚠️ ESTADO: POR DEBAJO DEL OBJETIVO\n"
    
    await update.message.reply_text(mensaje)

# Comando: /resumen_mensual
async def resumen_mensual_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    datos = cargar_datos()
    mensaje = generar_resumen_mensual_completo(datos)
    await update.message.reply_text(mensaje)

# Comando: /configurar_resumen
async def configurar_resumen(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    
    datos = cargar_datos()
    if "configuracion" not in datos:
        datos["configuracion"] = {}
    datos["configuracion"]["chat_id_resumen"] = chat_id
    guardar_datos(datos)
    
    await update.message.reply_text(
        "✅ Grupo configurado para recibir resumen automático\n\n"
        f"Chat ID: {chat_id}\n"
        f"Puedes usar /resumen_mensual cuando quieras ver el resumen"
    )

# Comando: /obtener_chat_id
async def obtener_chat_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    await update.message.reply_text(
        f"📌 Chat ID de este grupo: {chat_id}\n\n"
        "Este ID se usa para configurar el resumen automático"
    )

# Comando: /ayuda
async def ayuda(update: Update, context: ContextTypes.DEFAULT_TYPE):
    help_text = """
🤖 COMANDOS DISPONIBLES:

💳 GASTOS:
/registrar_gasto - Registrar un nuevo gasto
/estado_semana - Ver estado detallado de la semana actual
/proyeccion - Ver proyección de gastos y ahorro
/resumen - Ver resumen completo

📊 REPORTES MENSUALES:
/resumen_mensual - Ver resumen detallado del mes con recomendaciones
/configurar_resumen - Configurar para recibir resumen automático

🔧 CONFIGURACIÓN:
/obtener_chat_id - Obtener ID del grupo
/configuracion - Ver configuración del sistema
/ayuda - Mostrar esta ayuda

🎯 SISTEMA DE CONTROL:
• Límite semanal: $220.000
• Objetivo de ahorro: $1.000.000
• Gasto máximo objetivo: $1.500.000 - $1.600.000
• Ciclo: Del 24 de abril al 23 de mayo
    """
    await update.message.reply_text(help_text)

# Comando: /configuracion
async def configuracion(update: Update, context: ContextTypes.DEFAULT_TYPE):
    config = f"""
⚙️ CONFIGURACIÓN DEL SISTEMA

💰 INGRESOS:
   Ingreso mensual: ${CONFIG['ingreso_mensual']:,.0f}
   Créditos automáticos: ${CONFIG['creditos_automaticos']:,.0f}
   Ingreso disponible: ${CONFIG['ingreso_disponible']:,.0f}

🎯 OBJETIVOS:
   Ahorro mensual: ${CONFIG['objetivo_ahorro_mensual']:,.0f}
   Gasto máximo: ${CONFIG['gasto_objetivo_min']:,.0f} - ${CONFIG['gasto_objetivo_max']:,.0f}

📅 CICLO:
   Inicio: {CONFIG['fecha_inicio_ciclo']}
   Duración: 30 días

📊 PRESUPUESTO SEMANAL:
   Supermercado: ${PRESUPUESTO_SEMANAL['supermercado']:,.0f}
   Carnicería: ${PRESUPUESTO_SEMANAL['carniceria']:,.0f}
   Nafta: ${PRESUPUESTO_SEMANAL['nafta']:,.0f}
   Total: ${CONFIG['limite_semanal']:,.0f}

📈 PRESUPUESTO MENSUAL:
   Supermercado: ${PRESUPUESTO_MENSUAL['supermercado']:,.0f}
   Carnicería: ${PRESUPUESTO_MENSUAL['carniceria']:,.0f}
   Nafta: ${PRESUPUESTO_MENSUAL['nafta']:,.0f}
   Servicios: ${PRESUPUESTO_MENSUAL['servicios']:,.0f}
   Seguro: ${PRESUPUESTO_MENSUAL['seguro']:,.0f}
   Mutual: ${PRESUPUESTO_MENSUAL['mutual']:,.0f}
   Farmacia: ${PRESUPUESTO_MENSUAL['farmacia']:,.0f}
   Apps: ${PRESUPUESTO_MENSUAL['apps']:,.0f}
   Total: ${sum(PRESUPUESTO_MENSUAL.values()):,.0f}
    """
    await update.message.reply_text(config)

def main():
    TOKEN = "8759037996:AAHYYmmx3jIHJsZ-sVcqj-212o0DyJwa5XA"
    
    application = Application.builder().token(TOKEN).build()
    
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("registrar_gasto", registrar_gasto)],
        states={
            WAITING_AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, recibir_monto)],
            WAITING_CATEGORY: [CallbackQueryHandler(recibir_categoria)],
            WAITING_SUBCATEGORY: [CallbackQueryHandler(recibir_subcategoria)],
        },
        fallbacks=[CommandHandler("cancelar", lambda u, c: ConversationHandler.END)],
    )
    
    application.add_handler(CommandHandler("start", start))
    application.add_handler(conv_handler)
    application.add_handler(CommandHandler("estado_semana", estado_semana))
    application.add_handler(CommandHandler("proyeccion", proyeccion))
    application.add_handler(CommandHandler("resumen", resumen))
    application.add_handler(CommandHandler("resumen_mensual", resumen_mensual_cmd))
    application.add_handler(CommandHandler("ayuda", ayuda))
    application.add_handler(CommandHandler("configuracion", configuracion))
    application.add_handler(CommandHandler("configurar_resumen", configurar_resumen))
    application.add_handler(CommandHandler("obtener_chat_id", obtener_chat_id))
    
    print("✅ Bot iniciado correctamente")
    print("📌 Esperando mensajes...")
    application.run_polling()

if __name__ == "__main__":
    main()
