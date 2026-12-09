"""Genera las plantillas de referencia (plan B sin Stitch) en diseno/stitch/. Solo textos de interfaz y cifras agregadas del plan."""
import pathlib
D = pathlib.Path(__file__).parent / "stitch"
I = lambda n: f'<span class="material-symbols-outlined">{n}</span>'
NIV = lambda n, t: f'<span class="nivel nivel-{n}">{t}</span>'
MED = lambda m, t, ic: f'<span class="medida medida-{m}">{I(ic)}{t}</span>'
CSS = """<style>
body{margin:0}header{background:#fff;border-bottom:1px solid var(--borde);padding:10px 24px;display:flex;gap:24px;align-items:center}
header b{color:var(--marca);font-size:18px}nav{display:flex;gap:16px;flex:1}nav a{color:var(--texto-2);text-decoration:none;padding:4px 0}nav a.on{color:var(--marca);border-bottom:2px solid var(--marca);font-weight:600}
main{padding:16px 24px;display:grid;gap:16px}.fila{display:grid;gap:16px}.c4{grid-template-columns:repeat(4,1fr)}.c2{grid-template-columns:2fr 1fr}.c3{grid-template-columns:260px 1fr 380px}
.tarjeta{padding:14px}.frase{font-size:20px;font-weight:600;background:#fff;border-left:6px solid var(--nivel-critico);padding:14px 18px;border-radius:var(--radio-m)}
.barra{height:10px;background:var(--borde);border-radius:5px;overflow:hidden}.barra i{display:block;height:100%;background:var(--marca)}
.mapa{background:#E8EEF4;border-radius:var(--radio-m);min-height:260px;display:flex;align-items:center;justify-content:center;color:var(--texto-2)}
.fila-lista{display:flex;gap:10px;align-items:center;padding:10px 0;border-bottom:1px solid var(--borde)}
ul{margin:0;padding-left:18px}h2,h3{margin:0 0 8px}.movil{max-width:390px;margin:0 auto}.chip{border:1px solid var(--borde);border-radius:var(--radio-pill);padding:2px 10px;background:#fff}
</style>"""
def pag(t, cuerpo, nav="", movil=False):
    n = "".join(f'<a class="{"on" if x==nav else ""}" href="#">{x}</a>' for x in ["Tablero","Mapa","Plan","Alertas","Datos"])
    hd = "" if movil else f'<header><b>Territorio Previene</b><nav>{n}</nav><span class="chip">Ver como: Funcionario</span><span class="texto-2">● Datos aprobados · lote sample v1</span></header>'
    return f'<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{t}</title><link rel="stylesheet" href="../../web/css/tokens.css">{CSS}</head><body>{hd}<main class="{"movil" if movil else ""}">{cuerpo}</main></body></html>'
kpi = lambda v, l: f'<div class="tarjeta"><div class="kpi">{v}</div><div class="texto-2">{l}</div></div>'
zona = lambda i, z, a, m, d: f'<div class="fila-lista"><b class="num">{i}</b><div style="flex:1"><b>{z}</b> {a}<br><span class="texto-2">{d}</span></div>{m}</div>'
ia = f'<div class="tarjeta"><h3>{I("chat")} Pregúntele al plan</h3><div class="texto-2">Respuestas con datos del plan; corre en este equipo (IA local). La IA no calcula puntajes.</div><div style="margin-top:8px"><input style="width:100%;padding:8px;border:1px solid var(--borde);border-radius:var(--radio-s)" placeholder="¿Qué zonas atiendo primero?" aria-label="Pregunta al plan"></div><div style="margin-top:8px"><span class="chip">¿Qué zonas atiendo primero?</span> <span class="chip">¿Cuál es la meta del plan?</span></div></div>'
S = {}
S["P0"] = pag("P0 Tablero", f'''<div class="frase">«Atienda primero ZI-01, ZI-05 y ZI-04 (inundación): concentran 57 de los 153 inmuebles críticos.»</div>
<div class="fila c4">{kpi("153","críticos de 910 "+NIV("critico","Crítico"))}{kpi("940","personas en crítico")}{kpi("193","menores de 5 · 100 adultos mayores · 18 con discapacidad en crítico")}{kpi("109–136","de 153 críticos bajan de nivel · 641–849 personas salen")}</div>
<div class="fila c2"><div class="tarjeta"><h2>Zonas a atender primero</h2>
{zona(1,"ZI-01",I("water")+" Inundación",MED("mitigar","Mitigar","construction"),"50 inm · 290 pers · 72 menores de 5 · 18 críticos")}
{zona(2,"ZI-05",I("water")+" Inundación",MED("mitigar","Mitigar","construction"),"46 inm · 288 pers")}
{zona(3,"ZI-04",I("water")+" Inundación",MED("mitigar","Mitigar","construction"),"44 inm · 241 pers")}
{zona(4,"ZD-04",I("landslide")+" Deslizamiento",MED("mitigar","Mitigar","construction"),"39 inm · 204 pers")}
{zona(5,"ZD-01",I("landslide")+" Deslizamiento",MED("mitigar","Mitigar","construction"),"30 inm · 173 pers")}</div>
<div style="display:grid;gap:16px"><div class="mapa">Mapa pequeño · 14 zonas (clic = filtrar)</div>{ia}</div></div>
<div class="tarjeta"><h3>Distribución por nivel</h3>{NIV("critico","153")} {NIV("alto","317")} {NIV("medio","259")} {NIV("bajo","181")}
<p class="texto-2">Pendientes: 39 construcciones nuevas sin visita vigente · 992 hogares notificables · 1 dato por revisar</p></div>''', "Tablero")
S["P1"] = pag("P1 Mapa y lista", f'''<div class="fila c3"><div class="tarjeta"><h3>Filtros</h3><p>Localidad · Barrio · Zona · Tipo de amenaza</p><p>{NIV("critico","Crítico")} {NIV("alto","Alto")} (quitar ×)</p><label><input type="checkbox"> Solo con menores de 5, adultos mayores o discapacidad</label><br><label><input type="checkbox"> Solo construcciones nuevas</label></div>
<div class="mapa" style="min-height:520px">Mapa · modos Amenaza | Riesgo | Vista pública · leyenda abajo a la izquierda</div>
<div class="tarjeta"><h3>Lista priorizada</h3>{zona(1,"INM-00001","","<span>"+NIV("critico","Crítico")+"</span>","Puntaje con barra · barrio · zona · "+I("child_care")+I("elderly"))}{zona(2,"INM-00002","","<span>"+NIV("critico","Crítico")+"</span>","Ningún dato real: ejemplo de fila")}<p class="texto-2">Ningún inmueble cumple estos filtros. [Quitar filtros]</p></div></div>''', "Mapa")
S["P2"] = pag("P2 Ficha del inmueble", f'''<div class="tarjeta" style="max-width:460px"><h2>INM-00473 · Las Garzas · ZI-07 {I("water")} Inundación</h2>
<div class="kpi">88,7 {NIV("critico","CRÍTICO")}</div><div class="texto-2">Posición 2 de 910</div><h3 style="margin-top:12px">Por qué tiene este puntaje</h3>
<ol><li>Está a 12 m del río, en amenaza alta <b>+33</b><div class="barra"><i style="width:80%"></i></div></li><li>La estructura está en mal estado <b>+8</b><div class="barra"><i style="width:20%"></i></div></li><li>Viven 12 personas <b>+7</b><div class="barra"><i style="width:18%"></i></div></li></ol>
<p>Amenaza 0,99 · Vulnerabilidad física 0,80 · Vulnerabilidad social 0,79</p><p>Quiénes viven aquí: 2 hogares · 12 personas<br>{I("child_care")} 3 menores de 5 · {I("elderly")} 3 adultos mayores · {I("accessible")} 0</p>
<p>{MED("mitigar","Mitigar","construction")}</p><button class="btn-primario">Imprimir ficha familiar</button></div>''', "Mapa")
S["P3"] = pag("P3 Plan de intervención", f'''<div class="fila c4">{kpi("404","mitigar")}{kpi("36","reubicar")}{kpi("54","vigilar y controlar")}{kpi("416","comunicar")}</div>
<div class="tarjeta"><h2>Plan por zona, amenaza y medida (orden por impacto)</h2>
{zona(1,"ZI-01",I("water")+" Inundación",MED("mitigar","Mitigar","construction"),"Efecto completo / mitad · filas expandibles con la regla")}
{zona(2,"ZI-05",I("water")+" Inundación",MED("reubicar","Reubicar","home_work"),"Última opción: solo riesgo no mitigable (regla R2). 36 viviendas, 219 personas · efecto: personas que salen de la zona")}
{zona(3,"—","",MED("vigilar","Vigilar y controlar","visibility"),"Construcciones sin visita vigente")}
{zona(4,"—","",MED("comunicar","Comunicar","campaign"),"Informar a hogares (al final del orden)")}
<button class="btn-primario">Exportar CSV</button> <button class="btn-primario">Vista imprimible</button></div>{ia}''', "Plan")
S["P5"] = pag("P5 Calidad de datos", f'''<div class="tarjeta"><b>① Cargar → ② Revisar → ③ Aprobar → ④ Qué cambió</b></div>
<div class="fila c4"><div class="tarjeta"><h3>{I("check_circle")} Corregido automáticamente (51)</h3>5 duplicados · 3 coordenadas invertidas · 6 barrios · 37 vacíos con el peor caso<br><a href="#">Ver cambios</a></div>
<div class="tarjeta"><h3>{I("flag")} Marcado para tener en cuenta (138)</h3>39 construcciones 2026 sin visita vigente · 27 visitas anteriores a la construcción · 19 en dos zonas<br><a href="#">Ver</a></div>
<div class="tarjeta"><h3>{I("front_hand")} Necesita su decisión (1)</h3>EVT-0133, evento con fecha futura (13 dic 2026)<br><button class="btn-primario">Aprobar tal cual</button> <button class="btn-primario">Corregir</button> <button class="btn-primario">Excluir</button></div>
<div class="tarjeta"><h3>{I("auto_awesome")} Sugerencias (IA local)</h3>«¿Quiso decir “Las Garzas”?» Solo sugiere; nunca aplica. Usted decide.<br><button class="btn-primario">Aceptar</button> <button class="btn-primario">Rechazar</button></div></div>
<div class="tarjeta"><button class="btn-primario" disabled>Aprobar y recalcular</button><div class="texto-2">Hay 1 decisión pendiente que bloquea la aprobación.</div></div>''', "Datos")
S["C1"] = pag("C1 Mi barrio", f'''<h2>¿Cómo está mi barrio?</h2><input style="padding:12px;border:1px solid var(--borde);border-radius:var(--radio-s);font-size:16px" placeholder="Buscar barrio…" aria-label="Buscar barrio">
<div class="tarjeta"><h3>Las Garzas · Localidad Norte</h3><p>Amenaza: inundación por desbordamiento e incendio</p><p>Nivel predominante: {NIV("alto","Alto")}</p><p>{I("check_circle")} Sin alerta de lluvia activa</p></div>
<div class="tarjeta"><h3>Qué hacer</h3><b>Antes</b> · <b>Durante</b> · <b>Después</b><p class="texto-2">Tarjetas por amenaza</p></div>
<div class="mapa">Mapa de zonas: solo polígonos, sin puntos de inmuebles</div><p class="texto-2" style="font-size:16px">Inmuebles por nivel en la zona: Crítico «menos de 5»…</p>''', movil=True)
S["M1"] = pag("M1 Agenda de visitas", f'''<h2>Visitas por hacer (54)</h2><span class="chip">Localidad: recordada</span>
<div class="tarjeta"><b>Barrio ejemplo</b> {NIV("alto","Alto")}<br>Dirección aproximada<br>Construcción 2026 sin visita técnica<br><button class="btn-primario">Cómo llegar</button> <a href="#">Ver ficha</a></div>
<div class="tarjeta"><b>Barrio ejemplo 2</b> {NIV("medio","Medio")}<br>Dirección aproximada<br>Construcción 2026 sin visita técnica<br><button class="btn-primario">Cómo llegar</button> <a href="#">Ver ficha</a></div>''', movil=True)
S["C2"] = pag("C2 Ficha familiar", f'''<div style="background:#fff;border:1px solid #000;padding:32px;max-width:700px;margin:auto"><h2>Entidad territorial (genérica)</h2><p>Barrio: Las Garzas · Zona: ZI-07 (sin nombre ni documento)</p>
<div style="font-size:48px;font-weight:800">{NIV("critico","NIVEL CRÍTICO")}</div><h3>Por qué</h3><ol><li>Está a 12 m del río, en amenaza alta</li><li>La estructura está en mal estado</li><li>Viven 12 personas</li></ol>
<h3>Qué hacer</h3><b>Antes</b> · <b>Durante</b> · <b>Después</b> (según la amenaza)<p>Punto de encuentro: genérico · Línea de emergencias: genérica</p></div>''', movil=True)
S["P6"] = pag("P6 Alertas de lluvia", f'''<div class="tarjeta"><h2>Septiembre de 2026 por estación</h2><div class="mapa">Línea de tiempo con el umbral de cada zona; horas sobre el umbral marcadas</div></div>
<div class="fila c4"><div class="tarjeta"><b>ZI-06</b> superó su umbral de 25 mm/h 5 veces</div><div class="tarjeta"><b>ZI-01, ZI-04, ZI-05</b>: 3 veces</div><div class="tarjeta"><b>ZD-02, ZD-05</b>: 0</div><div class="tarjeta"><b>Zonas ZF</b>: Sin umbral de lluvia (amenaza de incendio)</div></div>
<button class="btn-primario">Simular alerta a la zona</button>''', "Alertas")
S["P7"] = pag("P7 Pregúntele al plan", f'''<div style="max-width:420px">{ia}<div class="tarjeta" style="margin-top:12px"><b>Respuesta</b><p>Texto con cifras tomadas del plan. {NIV("medio","Verificada")}</p><div class="texto-2">Fuente: plan_por_grupo · Procesado en este equipo, sin enviar datos a la nube.</div></div></div>''', "Plan")
for k, v in S.items(): (D / f"{k}.html").write_text(v, encoding="utf-8")
print(len(S), "plantillas")
