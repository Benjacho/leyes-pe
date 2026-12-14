(() => {
  const app = document.getElementById("lt-app");
  if (!app) return;

  const root = document.documentElement;
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const NUMF = new Intl.NumberFormat("en-US");
  const DECF = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });
  const fmt = (n) => NUMF.format(n);
  const nWord = (n, one, many) => `${fmt(n)} ${n === 1 ? one : many}`;
  const reEsc = (s) => String(s).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const fold = (s) =>
    String(s ?? "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase();
  const reduceMQ = matchMedia("(prefers-reduced-motion: reduce)");

  const SPIJ = "https://spij.minjus.gob.pe/spij-ext-web/#/detallenorma/";
  const SITE = "https://leyes-pe.crafter.ing/lint";
  const MAX_FILE = 2 * 1024 * 1024;
  const MAX_CARDS = 300;
  const SEV_RANK = { alta: 0, media: 1, ok: 2 };
  const MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
  const B0 = String.raw`(?<![\p{L}\d])`;
  const B1 = String.raw`(?![\p{L}\d])`;
  const NUM_OPT = String.raw`(?:N(?:\.?\s*[°º]|ro\.?|o\.|\.)?\s*)?`;
  const spijUrl = (id) => (/^H\d{3,9}$/.test(String(id ?? "")) ? `${SPIJ}${id}` : "");
  const safeUrl = (u) => {
    const s = String(u ?? "");
    if (/^https:\/\/[^\s"'<>]+$/.test(s)) return s;
    if (/^\/(?!\/)[^\s"'<>]*$/.test(s)) return s;
    return "";
  };

  /* built-in fallback index: real SPIJ article ranges for the most cited norms, synced from lint-index.json */

  const FALLBACK = {
    "generated_at": "2026-12-10",
    "stats": {
      "laws": 85,
      "articles": 11032,
      "repealed": 641,
      "agencies": 10
    },
    "laws": [
      {
        "id": "CON-1993",
        "title": "Constitución Política del Perú de 1993",
        "short": "Constitución",
        "spij_id": "H682678",
        "status": "in_force",
        "aliases": [
          "Constitución Política del Perú",
          "Constitución Política",
          "la Constitución",
          "Constitución"
        ],
        "a": "1-206,7-A,14-A,34-A,39-A,90-A,102-A,102-B",
        "r": "90-A",
        "max_num": 206
      },
      {
        "id": "DS-006-2026-JUS",
        "title": "TUO de la Ley N.° 27444 - LPAG (D.S. N.° 006-2026-JUS)",
        "short": "TUO LPAG 2026",
        "spij_id": "H1437910",
        "status": "in_force",
        "aliases": [
          "Ley del Procedimiento Administrativo General",
          "Ley 27444",
          "Decreto Supremo 006-2026-JUS",
          "Texto Único Ordenado de la Ley 27444",
          "TUO de la Ley 27444",
          "TUO de la LPAG",
          "LPAG",
          "Ley de Procedimiento Administrativo General"
        ],
        "a": "1-244,TP-I,TP-II,TP-III,TP-IV,TP-V,TP-VI,TP-VII,TP-VIII,29-A,29-B,33-A,33-B,36-A,36-B,39-A,39-B,41-A,49-A,49-B,228-A,228-B,228-C,228-D,228-E,228-F,228-G,228-H,231-A,233-A,236-A,237-A",
        "r": "210",
        "max_num": 244
      },
      {
        "id": "DL-295",
        "title": "Código Civil (D.L. N.° 295)",
        "short": "Código Civil",
        "spij_id": "H682684",
        "status": "in_force",
        "aliases": [
          "Código Civil",
          "Decreto Legislativo 295"
        ],
        "a": "1-2122,TP-I,TP-II,TP-III,TP-IV,TP-V,TP-VI,TP-VII,TP-VIII,TP-IX,TP-X,45-A,45-B,46-A,141-A,233-A,345-A,568-A,659-A,659-B,659-C,659-D,659-E,659-F,659-G,659-H,1976-A,2017-A",
        "r": "70-75,228-229,244-247,392,403-404,416,464,511,569-572,578,580-582,592,612,614,693-694,883,1055-1090,1217,1906-1922,1975-1976,2064",
        "max_num": 2122
      },
      {
        "id": "DL-635",
        "title": "Código Penal (D.L. N.° 635)",
        "short": "Código Penal",
        "spij_id": "H682692",
        "status": "in_force",
        "aliases": [
          "Código Penal",
          "Decreto Legislativo 635"
        ],
        "a": "1-152,154-200,203,215-216,220,223-224,233-235,245,262,264,266,272,296,305,312,317,319-320,323,TP-I,TP-II,TP-III,TP-IV,TP-V,TP-VI,TP-VII,TP-VIII,TP-IX,TP-X,29-A,30-A,45-A,46-A,46-B,46-C,46-D,46-E,50-A,52-A,52-B,88-A,105-A,108-A,108-B,108-C,108-D,121-A,121-B,122-A,122-B,124-A,124-B,125-A,129-A,129-B,129-C,129-D,129-E,129-F,129-G,129-H,129-I,129-J,129-K,129-L,129-M,129-N,129-O,129-P,129-Q,148-A,151-A,154-A,154-B,162-A,162-B,168-A,173-A,176-A,176-B,176-C,176-D,178-A,181-B,183-B,184-A,186-A,189-A,189-B,189-C,194-A,196-A,198-A,200-A,296-A,296-B,398-B,401-B,UNICO",
        "r": "182,121-A,122-A,173-A",
        "max_num": 401
      },
      {
        "id": "RM-010-93-JUS",
        "title": "TUO del Código Procesal Civil (R.M. N.° 010-93-JUS)",
        "short": "CPC",
        "spij_id": "H682685",
        "status": "in_force",
        "aliases": [
          "Código Procesal Civil",
          "Decreto Legislativo 768"
        ],
        "a": "1-847,TP-I,TP-II,TP-III,TP-IV,TP-V,TP-VI,TP-VII,TP-VIII,TP-IX,TP-X,119-A,392-A,506-A,523-A,565-A,566-A,647-A,690-A,690-B,690-C,690-D,690-E,690-F,692-A,705-A",
        "r": "22,156,326,329,385,389-390,399,469-472,540-545,693,696-703,713-714,718,392-A",
        "max_num": 847
      },
      {
        "id": "DL-957",
        "title": "Nuevo Código Procesal Penal (D.L. N.° 957)",
        "short": "NCPP",
        "spij_id": "H682695",
        "status": "in_force",
        "aliases": [
          "Nuevo Código Procesal Penal",
          "Código Procesal Penal",
          "Decreto Legislativo 957"
        ],
        "a": "1-566,TP-I,TP-II,TP-III,TP-IV,TP-V,TP-VI,TP-VII,TP-VIII,TP-IX,TP-X,68-A,119-A,201-A,221-A,230-A,261-A,268-A,268-B,287-A,292-A,312-A,313-A,341-A,473-A,476-A,481-A,521-A,521-B,521-C,523-A,523-B,544-A",
        "r": "",
        "max_num": 566
      },
      {
        "id": "LEY-31307",
        "title": "Nuevo Código Procesal Constitucional (Ley N.° 31307)",
        "short": "C. Proc. Constitucional",
        "spij_id": "H1288461",
        "status": "in_force",
        "aliases": [
          "Nuevo Código Procesal Constitucional",
          "Código Procesal Constitucional",
          "Ley 31307"
        ],
        "a": "1-124,TP-I,TP-II,TP-III,TP-IV,TP-V,TP-VI,TP-VII,TP-VIII,TP-IX,52-A",
        "r": "",
        "max_num": 124
      },
      {
        "id": "LEY-32069",
        "title": "Ley General de Contrataciones Públicas (Ley N.° 32069)",
        "short": "Ley 32069",
        "spij_id": "H1379381",
        "status": "in_force",
        "aliases": [
          "Ley General de Contrataciones Públicas",
          "Ley 32069"
        ],
        "a": "1-100",
        "r": "",
        "max_num": 100
      },
      {
        "id": "DS-009-2025-EF",
        "title": "Reglamento de la Ley N.° 32069 (D.S. N.° 009-2025-EF)",
        "short": "Reglamento 32069",
        "spij_id": "H1394934",
        "status": "in_force",
        "aliases": [
          "Reglamento de la Ley General de Contrataciones Públicas",
          "Decreto Supremo 009-2025-EF",
          "Reglamento de la Ley 32069"
        ],
        "a": "1-389",
        "r": "",
        "max_num": 389
      },
      {
        "id": "LEY-29733",
        "title": "Ley de Protección de Datos Personales (Ley N.° 29733)",
        "short": "Ley N.° 29733",
        "spij_id": "H1034642",
        "status": "in_force",
        "aliases": [
          "Ley de Protección de Datos Personales",
          "Ley 29733"
        ],
        "a": "1-40",
        "r": "",
        "max_num": 40
      },
      {
        "id": "DS-016-2024-JUS",
        "title": "Reglamento de la Ley N.° 29733 (D.S. N.° 016-2024-JUS)",
        "short": "D.S. N.° 016-2024-JUS",
        "spij_id": "H1390746",
        "status": "in_force",
        "aliases": [
          "Reglamento de la Ley de Protección de Datos Personales",
          "Decreto Supremo 016-2024-JUS",
          "Reglamento de la Ley 29733"
        ],
        "a": "1-135,TP-I,TP-II,TP-III,TP-IV,TP-V,TP-VI,TP-VII,TP-VIII,TP-IX",
        "r": "",
        "max_num": 135
      },
      {
        "id": "LEY-27867",
        "title": "Ley Orgánica de Gobiernos Regionales (Ley N.° 27867)",
        "short": "Ley N.° 27867",
        "spij_id": "H835780",
        "status": "in_force",
        "aliases": [
          "Ley Orgánica de Gobiernos Regionales",
          "Ley 27867",
          "LOGR"
        ],
        "a": "1-92,11-A,11-B,14-A,29-A,73-A,90-A",
        "r": "73",
        "max_num": 92
      },
      {
        "id": "LEY-27972",
        "title": "Ley Orgánica de Municipalidades (Ley N.° 27972)",
        "short": "Ley N.° 27972",
        "spij_id": "H845702",
        "status": "in_force",
        "aliases": [
          "Ley Orgánica de Municipalidades",
          "Ley 27972",
          "LOM"
        ],
        "a": "1-166,TP-I,TP-II,TP-III,TP-IV,TP-V,TP-VI,TP-VII,TP-VIII,TP-IX,TP-X,13-A,52-A,52-B,119-A",
        "r": "",
        "max_num": 166
      },
      {
        "id": "LEY-28611",
        "title": "Ley General del Ambiente (Ley N.° 28611)",
        "short": "Ley N.° 28611",
        "spij_id": "H901891",
        "status": "in_force",
        "aliases": [
          "Ley General del Ambiente",
          "Ley 28611"
        ],
        "a": "1-154,TP-I,TP-II,TP-III,TP-IV,TP-V,TP-VI,TP-VII,TP-VIII,TP-IX,TP-X,TP-XI",
        "r": "",
        "max_num": 154
      },
      {
        "id": "LEY-27446",
        "title": "Ley del SEIA (Ley N.° 27446)",
        "short": "Ley N.° 27446",
        "spij_id": "H806054",
        "status": "in_force",
        "aliases": [
          "Ley del Sistema Nacional de Evaluación del Impacto Ambiental",
          "Ley 27446",
          "Ley del SEIA"
        ],
        "a": "1-18",
        "r": "",
        "max_num": 18
      },
      {
        "id": "DL-1440",
        "title": "Sistema Nacional de Presupuesto Público (D.L. N.° 1440)",
        "short": "D.L. N.° 1440",
        "spij_id": "H1216408",
        "status": "in_force",
        "aliases": [
          "Sistema Nacional de Presupuesto Público",
          "Decreto Legislativo 1440"
        ],
        "a": "1-86",
        "r": "",
        "max_num": 86
      },
      {
        "id": "LEY-30057",
        "title": "Ley del Servicio Civil (Ley N.° 30057)",
        "short": "Ley N.° 30057",
        "spij_id": "H1081863",
        "status": "in_force",
        "aliases": [
          "Ley del Servicio Civil",
          "Ley 30057"
        ],
        "a": "1-98,TP-I,TP-II,TP-III,49-A",
        "r": "40-45",
        "max_num": 98
      },
      {
        "id": "LEY-31814",
        "title": "Ley que promueve el uso de la Inteligencia Artificial (Ley N.° 31814)",
        "short": "Ley de IA",
        "spij_id": "H1353263",
        "status": "in_force",
        "aliases": [
          "Ley 31814"
        ],
        "a": "1-5,UNICO",
        "r": "",
        "max_num": 5
      },
      {
        "id": "DL-654",
        "title": "Código de Ejecución Penal (D.L. N.° 654)",
        "short": "C. Ejecución Penal",
        "spij_id": "H751360",
        "status": "in_force",
        "aliases": [
          "Código de Ejecución Penal",
          "Decreto Legislativo 654"
        ],
        "a": "1-140,TP-I,TP-II,TP-III,TP-IV,TP-V,TP-VI,TP-VII,TP-VIII,TP-IX,TP-X,11-A,11-B,11-C,37-A,37-B,37-C,39-A,39-B,47-A,50-A,55-A,57-A,59-A,59-B,63-A,63-B,63-C,63-D,71-A,82-A,112-A,112-B,112-C,115-A",
        "r": "133-139,50-A,55-A",
        "max_num": 140
      }
    ],
    "repealed_laws": [
      {
        "id": "LEY-30225",
        "regex": "\\bLey\\s+(?:Org[aá]nica\\s+)?(?:N(?:\\.?\\s*[°º]|ro\\.?|o\\.|\\.)?\\s*)?30225\\b",
        "label": "Ley N.° 30225 (Ley de Contrataciones del Estado)",
        "replaced_by": "Ley N.° 32069 (Ley General de Contrataciones Públicas)",
        "spij_id": "H1105713",
        "replaced_spij": "H1379381"
      },
      {
        "id": "DS-082-2019-EF",
        "regex": "\\b(?:D\\.?\\s?S\\.?|Decreto\\s+Supremo)\\s*(?:N(?:\\.?\\s*[°º]|ro\\.?|o\\.|\\.)?\\s*)?0*82-2019-EF\\b",
        "label": "D.S. N.° 082-2019-EF (TUO de la Ley N.° 30225)",
        "replaced_by": "Ley N.° 32069 (Ley General de Contrataciones Públicas)",
        "spij_id": "H1230801",
        "replaced_spij": "H1379381"
      },
      {
        "id": "DS-004-2019-JUS",
        "regex": "\\b(?:D\\.?\\s?S\\.?|Decreto\\s+Supremo)\\s*(?:N(?:\\.?\\s*[°º]|ro\\.?|o\\.|\\.)?\\s*)?0*4-2019-JUS\\b",
        "label": "D.S. N.° 004-2019-JUS (TUO anterior de la Ley N.° 27444)",
        "replaced_by": "D.S. N.° 006-2026-JUS (TUO de la Ley N.° 27444 - LPAG)",
        "spij_id": "H1226958",
        "replaced_spij": "H1437910"
      },
      {
        "id": "LEY-28237",
        "regex": "\\bLey\\s+(?:N(?:\\.?\\s*[°º]|ro\\.?|o\\.|\\.)?\\s*)?28237\\b",
        "label": "Ley N.° 28237 (Código Procesal Constitucional de 2004)",
        "replaced_by": "Ley N.° 31307 (Nuevo Código Procesal Constitucional)",
        "spij_id": "",
        "replaced_spij": "H1288461"
      }
    ],
    "stale_agencies": [
      {
        "regex": "\\bOSCE\\b|Organismo\\s+Supervisor\\s+de\\s+las\\s+Contrataciones\\s+del\\s+Estado",
        "old": "OSCE",
        "current": "OECE (Ley N.° 32069)",
        "note": "El Organismo Supervisor de las Contrataciones del Estado fue reemplazado por el Organismo Especializado para las Contrataciones Públicas Eficientes (OECE) con la Ley N.° 32069.",
        "spij_id": "H1379381"
      },
      {
        "regex": "Tribunal\\s+de\\s+Contrataciones\\s+del\\s+Estado",
        "old": "Tribunal de Contrataciones del Estado",
        "current": "Tribunal de Contrataciones Públicas (Ley N.° 32069)",
        "note": "La Ley N.° 32069 denomina al órgano resolutivo Tribunal de Contrataciones Públicas.",
        "spij_id": "H1379381"
      },
      {
        "regex": "\\bCNM\\b|Consejo\\s+Nacional\\s+de\\s+la\\s+Magistratura",
        "old": "Consejo Nacional de la Magistratura (CNM)",
        "current": "Junta Nacional de Justicia, JNJ (Ley N.° 30904 y Ley N.° 30916)",
        "note": "La reforma constitucional de la Ley N.° 30904 (2019) reemplazó al CNM por la Junta Nacional de Justicia.",
        "spij_id": "H1228941"
      },
      {
        "regex": "\\bCONASEV\\b|Comisi[oó]n\\s+Nacional\\s+Supervisora\\s+de\\s+Empresas\\s+y\\s+Valores",
        "old": "CONASEV",
        "current": "Superintendencia del Mercado de Valores, SMV (Ley N.° 29782)",
        "note": "La Ley N.° 29782 (2011) renombró a CONASEV como Superintendencia del Mercado de Valores.",
        "spij_id": ""
      },
      {
        "regex": "\\bPROMUDEH\\b|\\bMIMDES\\b|Ministerio\\s+de\\s+Promoci[oó]n\\s+de\\s+la\\s+Mujer\\s+y\\s+del\\s+Desarrollo\\s+Humano|Ministerio\\s+de\\s+la\\s+Mujer\\s+y\\s+Desarrollo\\s+Social",
        "old": "PROMUDEH / MIMDES",
        "current": "Ministerio de la Mujer y Poblaciones Vulnerables, MIMP (D.L. N.° 1098)",
        "note": "El PROMUDEH pasó a ser MIMDES (2002) y luego MIMP con el D.L. N.° 1098 (2012).",
        "spij_id": ""
      },
      {
        "regex": "\\bCONAM\\b|Consejo\\s+Nacional\\s+del\\s+Ambiente",
        "old": "CONAM",
        "current": "Ministerio del Ambiente, MINAM (D.L. N.° 1013)",
        "note": "El D.L. N.° 1013 (2008) creó el MINAM y fusionó en él al Consejo Nacional del Ambiente.",
        "spij_id": ""
      },
      {
        "regex": "\\bCONSUCODE\\b|Consejo\\s+Superior\\s+de\\s+Contrataciones\\s+y\\s+Adquisiciones\\s+del\\s+Estado",
        "old": "CONSUCODE",
        "current": "OECE (Ley N.° 32069); antes OSCE (D.L. N.° 1017)",
        "note": "CONSUCODE fue sustituido por el OSCE en 2008 y este por el OECE con la Ley N.° 32069.",
        "spij_id": "H1379381"
      },
      {
        "regex": "\\bINRENA\\b|Instituto\\s+Nacional\\s+de\\s+Recursos\\s+Naturales",
        "old": "INRENA",
        "current": "SERNANP, SERFOR y ANA (D.L. N.° 1013 y D.S. N.° 030-2008-AG)",
        "note": "Las funciones del INRENA se distribuyeron entre SERNANP, SERFOR y la Autoridad Nacional del Agua.",
        "spij_id": ""
      },
      {
        "regex": "\\bPRONAA\\b|Programa\\s+Nacional\\s+de\\s+Asistencia\\s+Alimentaria",
        "old": "PRONAA",
        "current": "Extinguido por D.S. N.° 007-2012-MIDIS",
        "note": "El Programa Nacional de Asistencia Alimentaria fue extinguido en 2012.",
        "spij_id": ""
      },
      {
        "regex": "\\bCTARs?\\b|Consejos?\\s+Transitorios?\\s+de\\s+Administraci[oó]n\\s+Regional",
        "old": "CTAR",
        "current": "Gobiernos regionales (Ley N.° 27867, LOGR)",
        "note": "Los Consejos Transitorios de Administración Regional fueron reemplazados por los gobiernos regionales.",
        "spij_id": "H835780"
      }
    ],
    "presets": [
      {
        "id": "pl-00040",
        "label": "PL 00040-S · Ley MAPE",
        "tag": "Senado · Agenda",
        "source_url": "https://wb2server.congreso.gob.pe/spley-portal/#/senado/expediente/2026/40",
        "note": "Extracto sin errores de remisión: sus 6 choques de fondo están verificados en el monitor del Congreso.",
        "note_url": "/congreso?pl=00040-2026-2031-S",
        "text": "PROYECTO DE LEY N.° 00040-2026-2031-S\nPROPUESTA LEGISLATIVA REMITIDA POR LA CÁMARA DE DIPUTADOS - PROYECTO DE LEY DE LA PEQUEÑA MINERÍA Y MINERÍA ARTESANAL\nTexto aprobado en la Cámara de Diputados (dictamen Senado). Extracto: fragmentos literales de la fórmula legal cotejados con SPLey; las omisiones se marcan con […] y las notas de edición van entre corchetes.\n\nArtículo 11. […]\n[…] en virtud de un contrato de explotación o de cesión son los únicos responsables por los incumplimientos a la normativa ambiental y de seguridad y salud ocupacional que se deriven de sus actividades.\n\nArtículo 12. […]\n12.3 […] el cómputo del plazo a cargo del MINEM se suspende desde el vencimiento del plazo legal de la entidad requerida hasta la recepción del pronunciamiento correspondiente.\n\nArtículo 17. […]\n17.8 […] El MINEM, con apoyo de los gobiernos regionales, facilita a solicitud de parte la negociación de contratos de explotación o cesión.\n\nArtículo 22. […]\n[…] las acciones u omisiones que contravengan las obligaciones, prohibiciones, límites de producción o extensión, requisitos de trazabilidad, seguridad minera y disposiciones técnicas establecidas en la presente Ley y su Reglamento […]\n\nSEGUNDA DISPOSICIÓN COMPLEMENTARIA MODIFICATORIA\n[artículo 307-A del Código Penal, segundo párrafo]\nLa misma pena será aplicada al que realice actividad de exploración, extracción, explotación, beneficio u otra actividad minera según la ley de la materia, de recursos minerales metálicos o no metálicos, que cause o pueda causar perjuicio […]\n\nSEGUNDA DISPOSICIÓN COMPLEMENTARIA TRANSITORIA\nLas personas incorporadas al plazo de adecuación quedan temporalmente habilitadas para continuar desarrollando actividades mineras en las coordenadas declaradas […]\n"
      },
      {
        "id": "pl-00721",
        "label": "PL 00721 · EPM Agua",
        "tag": "Diputados · Dictamen",
        "source_url": "https://wb2server.congreso.gob.pe/spley-portal/#/diputados/expediente/2026/721",
        "note": "Las superposiciones en 40,000 y 100,000 conexiones están probadas en Lean 4 (PeLaw.Logic).",
        "note_url": "https://github.com/crafter-research/leyes-pe/blob/main/lean/PeLaw/Logic.lean#L52",
        "text": "PROYECTO DE LEY N.° 00721-2026-2031-CD\nPROPOSICIÓN LEGISLATIVA PARA GARANTIZAR LOS DERECHOS DE TRABAJADORES DE LAS EMPRESAS PRESTADORAS DE SERVICIOS DE AGUA POTABLE Y SANEAMIENTO PÚBLICAS DE ACCIONARIADO MUNICIPAL.\nIniciativa parlamentaria. Extracto: fragmentos literales del proyecto cotejados con SPLey; los tramos iii) y iv) del numeral 4.1 se transcriben de lean/PeLaw/Logic.lean. Las omisiones se marcan con […].\n\nArtículo 2. […]\n[…] sin que implique la eliminación, absorción, compensación ni sustitución del derecho a la negociación colectiva ni de los beneficios obtenidos mediante convenios colectivos o mandatos judiciales, los cuales mantienen plena vigencia, autonomía y exigibilidad.\n\nArtículo 4. […]\n4.1 […] Para efectos de lo dispuesto en el cuadro precedente, las EPM se agrupan de la siguiente manera: i) De 100 mil a 1 millón de conexiones - Grande 1, ii) De 40 mil a 100 mil conexiones - Grande 2, iii) De 15 mil a 40 mil conexiones - Mediana, y iv) Menos de 15 mil conexiones - Pequeña.\n4.1 Apruébese, previo informe favorable del MVCS y del MEF, el Tope de Ingreso Máximo Anual (TIMA) aplicable a las remuneraciones de los trabajadores de las EPM según la tabla siguiente:\n\nCUARTA DISPOSICIÓN COMPLEMENTARIA FINAL\nPara efectos de implementar las escalas remunerativas, dispuesto en la presente Ley, se exonera a las EPM de toda prohibición de reajustes, bonificaciones o incrementos remunerativos establecidos en las Leyes de Presupuesto del Sector Público.\n"
      },
      {
        "id": "ley-32069",
        "label": "Ley 32069 · Arts. 74, 89, 93 y 100",
        "tag": "Ley vigente · SPIJ",
        "source_url": "https://spij.minjus.gob.pe/spij-ext-web/#/detallenorma/H1379381",
        "note": "El rango imposible del art. 89 está probado en Lean 4 (PeLaw.Logic).",
        "note_url": "https://github.com/crafter-research/leyes-pe/blob/main/lean/PeLaw/Logic.lean#L18",
        "text": "LEY N.° 32069, LEY GENERAL DE CONTRATACIONES PÚBLICAS\nExtracto literal del texto consolidado del SPIJ (H1379381), snapshot del 10/12/2026: artículos 74, 89, 93 y 100.\n\nArtículo 74. Órgano competente para resolver el recurso de apelación\n74.1. El recurso de apelación es conocido y resuelto por las siguientes autoridades:\na) El Tribunal de Contrataciones del Estado, cuando se trate de procedimientos de selección cuya cuantía sea superior a cincuenta UIT y de procedimientos para implementar o extender la vigencia de los catálogos electrónicos de acuerdos marco. Los actos que declaren la nulidad de oficio u otros emitidos por la autoridad de la gestión administrativa o el titular de la entidad que afecten la continuidad del procedimiento de selección, distintos de aquellos que resuelven los recursos de apelación, solo pueden impugnarse ante el Tribunal de Contrataciones del Estado.\nb) La autoridad de la gestión administrativa de la entidad contratante, en los demás casos. Esta autoridad verifica que, en las actuaciones del recurso, al interior de la entidad contratante, no participen quienes hayan intervenido en el mismo proceso de contratación.\n74.2. En el caso de las compras corporativas, compras por encargo y compras centralizadas, las atribuciones de la entidad contratante son ejercidas por la entidad que conduce el procedimiento de selección correspondiente.\n\nArtículo 89. Multa\n89.1. La sanción de multa es impuesta por la comisión de las infracciones señaladas en los literales a), b), c), d) y e), del párrafo 87.1 del artículo 87 de la presente ley, siempre que se trate de la primera o segunda comisión de infracción en los últimos cuatro años.\n89.2. La multa no es menor de 3 % ni mayor del 10 % del monto de la oferta económica o del contrato. En ningún caso puede ser inferior a una UIT. Si no pudiera determinarse el monto de la oferta económica o del contrato, la multa será entre una y quince UIT.\n89.3. En el caso de las micro y pequeñas empresas, la multa no puede ser mayor al 8 % de la oferta económica o del contrato. Cuando no se pueda determinar el monto de la oferta económica o el contrato, la multa no puede ser mayor a ocho UIT.\n89.4. En el caso de los contratos menores y aquellos derivados de los catálogos electrónicos de acuerdo marco cuyo valor corresponda a contratos menores, el Tribunal de Contrataciones Públicas puede imponer una multa por debajo de los montos indicados.\n89.5. En caso de no pagarse la multa impuesta en el plazo establecido, el OECE puede iniciar los actos de ejecución coactiva correspondientes. La falta de pago de la multa es un criterio de graduación para las siguientes infracciones cometidas por el proveedor.\n89.6. El reglamento establece descuentos de hasta el 30 % por el pronto pago de las multas.\n\nArtículo 93. Prescripción de las infracciones administrativas\n93.1. Las infracciones establecidas en la presente ley prescriben, para efectos de las sanciones, a los cuatro años de cometida de acuerdo con la clasificación de tipos infractores, en concordancia con lo establecido en el artículo 252 del Texto Único Ordenado de la Ley 27444, Ley del Procedimiento Administrativo General, aprobado mediante Decreto Supremo 004-2019-JUS.\n93.2. Tratándose de la infracción contenida en el literal m) del párrafo 87.1 del artículo 87 de la presente ley, la sanción prescribe a los siete años de cometida la infracción.\n93.3. El plazo de prescripción se suspende en los siguientes supuestos:\na) Cuando para la determinación de responsabilidad sea necesario contar previamente con decisión judicial o arbitral. En este supuesto, la suspensión es por el periodo que dure dicho proceso jurisdiccional.\nb) Cuando el Poder Judicial ordene la suspensión del procedimiento sancionador.\n\nArtículo 100. Criterios para la aplicación de sanciones por OECE\n100.1. La responsabilidad derivada de las infracciones previstas en el párrafo 94.2 del artículo 94 es objetiva, salvo en aquellos tipos infractores que admitan la posibilidad de justificar la conducta.\n100.2. El reglamento establece las reglas del procedimiento sancionador, los rangos correspondientes a las sanciones establecidas en los literales b) y c) del párrafo 94.2 del artículo 94 de la presente ley. La gradualidad, proporcionalidad, caducidad, eximentes de responsabilidad de la imposición de la sanción y demás reglas necesarias se determinan conforme a lo previsto en al párrafo 92.2 del artículo 92 de la presente ley.\n100.3. Las infracciones establecidas en el presente artículo prescriben, a los cuatro años de cometidas, en concordancia con lo establecido en el artículo 252 del Texto Único Ordenado de la Ley 27444, Ley del Procedimiento Administrativo General, aprobado mediante Decreto Supremo 004-2019-JUS.\n"
      },
      {
        "id": "dl-654",
        "label": "D.L. 654 · Constitución de 1979",
        "tag": "Código de Ejecución Penal",
        "source_url": "https://spij.minjus.gob.pe/spij-ext-web/#/detallenorma/H751360",
        "note": "Caso 04 del observatorio: remisiones a la numeración de la Constitución de 1979.",
        "note_url": "/#caso-04",
        "text": "DECRETO LEGISLATIVO N.° 654, CÓDIGO DE EJECUCIÓN PENAL\nExtracto literal del texto consolidado del SPIJ (H751360), snapshot del 10/12/2026: artículos I del Título Preliminar y 114.\n\nArtículo I.- Este Código, de acuerdo con el artículo 234 de la Constitución Política del Perú(*), regula la ejecución de las siguientes penas dictadas por los órganos jurisdiccionales competentes:\n1.- Pena privativa de libertad.\n2.- Penas restrictivas de libertad.\n3.- Penas limitativas de derechos.\nComprende, también, las medidas de seguridad.\nObjetivos de la Ejecución Penal\n\nArtículo 114.- El personal de seguridad se rige por un reglamento especial. Porta armas reglamentarias para el cumplimiento de sus funciones, observándose lo dispuesto por el artículo 285 de la Constitución Política del Perú.\n"
      },
      {
        "id": "ds-016-2024-jus",
        "label": "D.S. 016-2024-JUS · Protección de Datos",
        "tag": "Reglamento · SPIJ",
        "source_url": "https://spij.minjus.gob.pe/spij-ext-web/#/detallenorma/H1390746",
        "note": "",
        "note_url": "",
        "text": "DECRETO SUPREMO N.° 016-2024-JUS, REGLAMENTO DE LA LEY N.° 29733\nExtracto literal del texto consolidado del SPIJ (H1390746), snapshot del 10/12/2026: artículos II del Título Preliminar, 45, 90, 96, 111 y 117.\n\nArtículo II. Finalidad\nEl presente Reglamento tiene por finalidad garantizar una adecuada tutela del derecho fundamental a la protección de datos personales establecido en el numeral 6 del artículo 2 de la Constitución Política del Perú y la Ley N.º 29733, Ley de Protección de Datos Personales, frente a los riesgos que pueden generar el uso de las nuevas tecnologías digitales.\n\nArtículo 45. Procedimiento\n45.1 Los titulares de los bancos de datos personales solicitan la inscripción de los bancos de datos ante el Registro Nacional de Protección de Datos Personales, vía formulario, ante la Dirección de Protección de Datos Personales.\n45.2 El procedimiento de inscripción es de aprobación automática y se rige conforme las disposiciones establecidas en el artículo 31 de la Ley Nº 27444, Ley del Procedimiento Administrativo General o norma que lo sustituya.\nMEDIDAS DE SEGURIDAD\n\nArtículo 90. Contestación a la reclamación\nCuando la Dirección de Protección de Datos Personales haya admitido a trámite la reclamación, se corre traslado al reclamado y se otorga un plazo de quince (15) días sujetándose a lo dispuesto por el artículo 223 de la Ley Nº 27444, Ley de Procedimiento Administrativo General u otra que la sustituya.\n\nArtículo 96. Inicio de la actividad de fiscalización\n96.1 La actividad de fiscalización se inicia siempre de oficio como consecuencia de:\n1. Iniciativa directa de la Dirección de Fiscalización e Instrucción; o,\n2. Por denuncia de cualquier entidad pública, persona natural o jurídica.\n96.2 En todos los casos, la Dirección de Fiscalización e Instrucción requiere al titular del banco de datos personales, al encargado o a quien resulte responsable, información relativa al tratamiento de datos personales o la documentación necesaria.\n96.3 Para efectos de la actividad fiscalizadora, la Dirección de Fiscalización e Instrucción está facultada para ejecutar las actividades dispuestas en el artículo 228-B de la Ley Nº 27444, Ley del Procedimiento Administrativo General u otro que la sustituya.\n\nArtículo 111. Inicio del procedimiento sancionador\n111.1 El procedimiento sancionador se inicia con la notificación de la resolución de imputación de cargos a los administrados, la cual es realizada por la Dirección de Fiscalización e Instrucción, de conformidad con lo dispuesto en el numeral 3 del artículo 234 de la Ley Nº 27444, Ley de Procedimiento Administrativo General u otro que la sustituya.\n111.2 El denunciante puede interponer recurso de apelación contra la resolución que declara el archivo o la improcedencia total o parcial de su denuncia.\n\nArtículo 117. Concurso de infracciones\n117.1 Cuando una misma conducta o hecho califique como más de una infracción se aplica la multa determinada para la infracción de mayor gravedad, conforme al numeral 6 del artículo 230 de la Ley Nº 27444, Ley del Procedimiento Administrativo General u otro que la sustituya.\n117.2 Cuando varias conductas o hechos califiquen como infracciones independientes, se aplica la suma de las multas determinadas previamente y de manera individualizada, hasta un máximo del doble de la sanción aplicable por la infracción más grave.\n"
      },
      {
        "id": "limpio",
        "label": "Texto limpio (0 errores)",
        "tag": "Control",
        "source_url": "",
        "note": "Texto de control redactado por leyes-pe: debe dar 0 hallazgos y solo citas vivas.",
        "note_url": "",
        "text": "PROYECTO DE LEY DE CONTROL\nTexto de prueba redactado por leyes-pe para comprobar que el linter no inventa alarmas.\n\nLEY QUE FORTALECE LA TRANSPARENCIA EN EL TRATAMIENTO DE DATOS PERSONALES A CARGO DE LAS ENTIDADES PÚBLICAS\n\nArtículo 1. Objeto\nLa presente ley tiene por objeto fortalecer la transparencia en el tratamiento de datos personales a cargo de las entidades públicas, en el marco del numeral 6 del artículo 2 de la Constitución Política del Perú.\n\nArtículo 2. Ámbito de aplicación\nLa presente ley se aplica a las entidades señaladas en el artículo I del Título Preliminar del Texto Único Ordenado de la Ley N.° 27444, Ley del Procedimiento Administrativo General, aprobado por Decreto Supremo N.° 006-2026-JUS.\n\nArtículo 3. Obligaciones de las entidades\nLas entidades públicas:\na) publican en su portal institucional la relación de los bancos de datos personales a su cargo;\nb) informan a los titulares de los datos personales conforme al artículo 18 de la Ley N.° 29733, Ley de Protección de Datos Personales; y\nc) aplican las medidas de seguridad previstas en el artículo 16 de la Ley N.° 29733.\n\nArtículo 4. Régimen sancionador\nEl incumplimiento de las obligaciones previstas en el artículo 3 de la presente ley se sanciona conforme a los artículos 38 y 39 de la Ley N.° 29733.\n\nDISPOSICIONES COMPLEMENTARIAS FINALES\n\nPRIMERA. Financiamiento\nLa implementación de la presente ley se financia con cargo al presupuesto institucional de las entidades involucradas, sin demandar recursos adicionales al Tesoro Público.\n\nSEGUNDA. Vigencia\nLa presente ley entra en vigencia al día siguiente de su publicación en el diario oficial El Peruano.\n"
      }
    ]
  };

  /* index normalization */

  const FLEX = new Map([
    ["a", "[aá]"],
    ["á", "[aá]"],
    ["e", "[eé]"],
    ["é", "[eé]"],
    ["i", "[ií]"],
    ["í", "[ií]"],
    ["o", "[oó]"],
    ["ó", "[oó]"],
    ["u", "[uúü]"],
    ["ú", "[uúü]"],
    ["ü", "[uúü]"],
  ]);
  const flex = (t) =>
    Array.from(String(t))
      .map((c) => FLEX.get(c.toLowerCase()) ?? reEsc(c))
      .join("");
  const numSrc = (t) => {
    const m = /^(\d+)(-\d{2,4}-[A-Za-z]{2,6})$/.exec(t);
    return m ? `0*${Number(m[1])}${reEsc(m[2].toUpperCase())}` : reEsc(t);
  };

  const KIND_RES = [
    [/^LEY-(\d{3,6})$/, (m) => String.raw`\bLey\s+(?:Org[aá]nica\s+)?${NUM_OPT}${m[1]}\b`],
    [/^DL-(\d{2,5})$/, (m) => String.raw`\b(?:Decreto\s+Legislativo|D\.?\s?Leg\.?|D\.?\s?L\.?)\s*${NUM_OPT}${m[1]}\b`],
    [/^DS-(\d{1,4})-(\d{2,4})-([A-Z]{2,6})$/, (m) => String.raw`\b(?:Decreto\s+Supremo|D\.?\s?S\.?)\s*${NUM_OPT}0*${Number(m[1])}-${m[2]}-${m[3]}\b`],
    [/^RM-(\d{1,4})-(\d{2,4})-([A-Z]{2,6})$/, (m) => String.raw`\b(?:Resoluci[oó]n\s+Ministerial|R\.?\s?M\.?)\s*${NUM_OPT}0*${Number(m[1])}-${m[2]}-${m[3]}\b`],
    [/^CON-1993$/, () => String.raw`\bConstituci[oó]n\b`],
  ];

  function aliasSrc(alias) {
    const a = String(alias ?? "")
      .trim()
      .replace(/\s+/g, " ");
    if (a.length < 3) return null;
    let m = /^Ley(?:\s+Org[aá]nica)?\s+(?:N\S*\s*)?(\d{3,6})$/iu.exec(a);
    if (m) return { src: String.raw`\bLey\s+(?:Org[aá]nica\s+)?${NUM_OPT}${m[1]}\b`, cs: false };
    m = /^(?:Decreto\s+Legislativo|D\.?\s?Leg\.?|D\.?\s?L\.?)\s+(?:N\S*\s*)?(\d{2,5})$/iu.exec(a);
    if (m) return { src: String.raw`\b(?:Decreto\s+Legislativo|D\.?\s?Leg\.?|D\.?\s?L\.?)\s*${NUM_OPT}${m[1]}\b`, cs: false };
    m = /^(?:Decreto\s+Supremo|D\.?\s?S\.?)\s+(?:N\S*\s*)?(\d{1,4})-(\d{2,4})-([A-Z]{2,6})$/iu.exec(a);
    if (m)
      return { src: String.raw`\b(?:Decreto\s+Supremo|D\.?\s?S\.?)\s*${NUM_OPT}0*${Number(m[1])}-${m[2]}-${m[3].toUpperCase()}\b`, cs: false };
    m = /^(?:Resoluci[oó]n\s+Ministerial|R\.?\s?M\.?)\s+(?:N\S*\s*)?(\d{1,4})-(\d{2,4})-([A-Z]{2,6})$/iu.exec(a);
    if (m)
      return {
        src: String.raw`\b(?:Resoluci[oó]n\s+Ministerial|R\.?\s?M\.?)\s*${NUM_OPT}0*${Number(m[1])}-${m[2]}-${m[3].toUpperCase()}\b`,
        cs: false,
      };
    m = /^(\d{1,4})-(\d{2,4})-([A-Z]{2,6})$/iu.exec(a);
    if (m) return { src: String.raw`(?<![\d-])0*${Number(m[1])}-${m[2]}-${m[3].toUpperCase()}\b`, cs: false };
    if (/^[A-ZÁÉÍÓÚÑ]{2,8}$/u.test(a)) return { src: `${B0}${reEsc(a)}${B1}`, cs: true };
    const parts = [];
    for (const tok of a.split(" ")) {
      if (/^N(?:\.?[°º]|ro\.?|o\.|\.)$/iu.test(tok)) continue;
      parts.push(/^\d/.test(tok) ? `${NUM_OPT}${numSrc(tok)}` : flex(tok));
    }
    if (!parts.length) return null;
    return { src: `${B0}${parts.join(String.raw`\s+`)}${B1}`, cs: false };
  }

  function compileRe(src, flags) {
    for (const f of [flags, flags.replace("u", "")]) {
      try {
        return new RegExp(src, f);
      } catch {
        /* retry without the unicode flag */
      }
    }
    return null;
  }

  function expandList(v) {
    if (Array.isArray(v)) return v.map((x) => String(x).trim().toUpperCase()).filter(Boolean);
    const out = [];
    for (const tok of String(v ?? "").split(",")) {
      const t = tok.trim();
      if (!t) continue;
      const m = /^(\d+)-(\d+)$/.exec(t);
      if (m) {
        const hi = Math.min(Number(m[2]), Number(m[1]) + 5000);
        for (let n = Number(m[1]); n <= hi; n++) out.push(String(n));
      } else out.push(t.toUpperCase());
    }
    return out;
  }

  const ROMAN = new Map([
    ["I", 1],
    ["V", 5],
    ["X", 10],
    ["L", 50],
  ]);
  const romanVal = (r) => {
    let v = 0;
    const s = String(r).toUpperCase();
    for (let i = 0; i < s.length; i++) {
      const a = ROMAN.get(s[i]) ?? 0;
      const b = ROMAN.get(s[i + 1]) ?? 0;
      v += a < b ? -a : a;
    }
    return v;
  };

  function normLaw(raw) {
    if (!raw || typeof raw.id !== "string" || !/^[A-Z0-9-]{3,40}$/.test(raw.id)) return null;
    const arts = new Set(expandList(raw.articles ?? raw.a));
    const repealed = new Set(expandList(raw.repealed ?? raw.r));
    let maxInt = 0;
    let sufMax = 0;
    let tpMax = "";
    for (const a of arts) {
      if (/^\d+$/.test(a)) maxInt = Math.max(maxInt, Number(a));
      else if (/^TP-[IVXL]+$/.test(a)) {
        if (!tpMax || romanVal(a.slice(3)) > romanVal(tpMax)) tpMax = a.slice(3);
      } else {
        const m = /^(\d+)-/.exec(a);
        if (m) sufMax = Math.max(sufMax, Number(m[1]));
      }
    }
    let ints = 0;
    for (let n = 1; n <= maxInt; n++) if (arts.has(String(n))) ints++;
    const maxNum = Number(raw.max_num) > 0 ? Number(raw.max_num) : maxInt;
    const title = String(raw.title || raw.id);
    const law = {
      id: raw.id,
      title,
      short: String(raw.short || title),
      spij: String(raw.spij_id || ""),
      url: spijUrl(raw.spij_id),
      status: /repeal|derog/i.test(String(raw.status ?? "")) ? "repealed" : "in_force",
      replacedBy: String(raw.replaced_by || ""),
      arts,
      repealed,
      maxNum,
      tpMax,
      complete: maxInt > 0 && ints === maxInt && sufMax <= maxInt && maxNum === maxInt,
      res: [],
    };
    const ci = [];
    const cs = [];
    for (const [re, mk] of KIND_RES) {
      const m = re.exec(law.id);
      if (m) ci.push(mk(m));
    }
    for (const al of Array.isArray(raw.aliases) ? raw.aliases : []) {
      const s = aliasSrc(al);
      if (!s || !compileRe(s.src, "u")) continue;
      (s.cs ? cs : ci).push(s.src);
    }
    if (ci.length) {
      const srcs = [...new Set(ci)].sort((x, y) => y.length - x.length);
      const re = compileRe(srcs.map((s) => `(?:${s})`).join("|"), "iu");
      if (re) law.res.push(re);
    }
    if (cs.length) {
      const re = compileRe([...new Set(cs)].map((s) => `(?:${s})`).join("|"), "u");
      if (re) law.res.push(re);
    }
    return law;
  }

  function normRepealed(raw) {
    if (!raw || typeof raw.regex !== "string") return null;
    const re = compileRe(raw.regex, "giu");
    if (!re) return null;
    return {
      id: String(raw.id || ""),
      re,
      label: String(raw.label || raw.id || "Norma derogada"),
      replacedBy: String(raw.replaced_by || ""),
      url: spijUrl(raw.spij_id),
      newUrl: spijUrl(raw.replaced_spij),
    };
  }

  function normAgency(raw) {
    if (!raw || typeof raw.regex !== "string") return null;
    const re = compileRe(raw.regex, "giu");
    if (!re) return null;
    return {
      re,
      old: String(raw.old || ""),
      current: String(raw.current || ""),
      note: String(raw.note || ""),
      url: spijUrl(raw.spij_id),
    };
  }

  function normPreset(raw) {
    if (!raw || typeof raw.id !== "string" || !/^[a-z0-9-]{1,40}$/.test(raw.id)) return null;
    if (typeof raw.text !== "string" || typeof raw.label !== "string") return null;
    return {
      id: raw.id,
      label: raw.label,
      tag: String(raw.tag || ""),
      url: safeUrl(raw.source_url),
      note: String(raw.note || ""),
      noteUrl: safeUrl(raw.note_url),
      text: raw.text.replace(/\r\n?/g, "\n"),
    };
  }

  const STATE = {
    source: "fallback",
    loadError: false,
    generatedAt: FALLBACK.generated_at,
    stats: { ...FALLBACK.stats },
    laws: [],
    repealed: [],
    agencies: [],
    presets: [],
    tc: {},
  };

  function applyIndex(raw, source) {
    const laws = (Array.isArray(raw.laws) ? raw.laws : []).map(normLaw).filter(Boolean);
    if (!laws.length) return false;
    const rep = (Array.isArray(raw.repealed_laws) ? raw.repealed_laws : []).map(normRepealed).filter(Boolean);
    const ag = (Array.isArray(raw.stale_agencies) ? raw.stale_agencies : []).map(normAgency).filter(Boolean);
    const pr = (Array.isArray(raw.presets) ? raw.presets : []).map(normPreset).filter(Boolean);
    STATE.laws = laws;
    if (rep.length || !STATE.repealed.length) STATE.repealed = rep;
    if (ag.length || !STATE.agencies.length) STATE.agencies = ag;
    if (pr.length || !STATE.presets.length) STATE.presets = pr;
    STATE.tc = raw.tc && typeof raw.tc === "object" ? raw.tc : {};
    STATE.source = source;
    if (/^\d{4}-\d{2}-\d{2}$/.test(String(raw.generated_at ?? ""))) STATE.generatedAt = raw.generated_at;
    const st = raw.stats && typeof raw.stats === "object" ? raw.stats : {};
    for (const k of ["laws", "articles", "repealed", "agencies"]) {
      if (Number(st[k]) > 0) STATE.stats[k] = Number(st[k]);
    }
    return true;
  }

  /* regexes */

  const ORDINALS = new Map([
    ["DECIMO PRIMERO", 11],
    ["DECIMOPRIMERO", 11],
    ["UNDECIMO", 11],
    ["DECIMO SEGUNDO", 12],
    ["DECIMOSEGUNDO", 12],
    ["DUODECIMO", 12],
    ["DECIMO TERCERO", 13],
    ["DECIMOTERCERO", 13],
    ["DECIMO CUARTO", 14],
    ["DECIMOCUARTO", 14],
    ["DECIMO QUINTO", 15],
    ["DECIMOQUINTO", 15],
    ["DECIMO SEXTO", 16],
    ["DECIMOSEXTO", 16],
    ["DECIMO SEPTIMO", 17],
    ["DECIMOSEPTIMO", 17],
    ["DECIMO OCTAVO", 18],
    ["DECIMOCTAVO", 18],
    ["DECIMO NOVENO", 19],
    ["DECIMONOVENO", 19],
    ["VIGESIMO", 20],
    ["PRIMERO", 1],
    ["PRIMERA", 1],
    ["SEGUNDO", 2],
    ["SEGUNDA", 2],
    ["TERCERO", 3],
    ["TERCERA", 3],
    ["CUARTO", 4],
    ["CUARTA", 4],
    ["QUINTO", 5],
    ["QUINTA", 5],
    ["SEXTO", 6],
    ["SEXTA", 6],
    ["SEPTIMO", 7],
    ["SEPTIMA", 7],
    ["OCTAVO", 8],
    ["OCTAVA", 8],
    ["NOVENO", 9],
    ["NOVENA", 9],
    ["DECIMO", 10],
    ["DECIMA", 10],
  ]);
  const ORD_ALT = [...ORDINALS.keys()]
    .sort((a, b) => b.length - a.length)
    .map((k) => k.split(" ").map(flex).join(String.raw`[ \t]+`))
    .join("|");

  const MD_LEAD = String.raw`^[ \t]*(?:>[ \t]*)?(?:#{1,6}[ \t]*)?(?:\*{1,2}|_{1,2})?`;
  const HDR_NUM_RE = new RegExp(
    `${MD_LEAD}${String.raw`(?:\(\d+\)[ \t]*)?([“"«][ \t]*)?((?:[Aa]rt[ií]culo|ART[IÍ]CULO|Art\.|ART\.)[ \t]+)(\d{1,4})(?:[ \t]*-[ \t]*([A-Z])(?![\p{L}])|[ \t]*[°º]?[ \t]*(bis|ter|qu[aá]ter)(?![\p{L}]))?[ \t]*(?:\.?[°º])?[ \t]*(?:\*{1,2}|_{1,2})?[ \t]*(?:\.-|\.\u2013|\.\u2014|-|\u2013|\u2014|\.|:|(?=[ \t]+[\p{Lu}“"«(])|$)`}`,
    "u",
  );
  const HDR_WORD_RE = new RegExp(
    `${MD_LEAD}${String.raw`([“"«][ \t]*)?(art[ií]culo[ \t]+)(`}${ORD_ALT}${String.raw`|[uú]nico|[IVXL]{1,6})(?![\p{L}\d])[ \t]*(?:[°º])?[ \t]*(?:\*{1,2}|_{1,2})?[ \t]*(?:\.-|\.\u2013|-|\u2013|\.|:|$)`}`,
    "iu",
  );
  const FORMULA_RE = new RegExp(
    String.raw`^(?:[IVX]+[.)-]?\s*|\d+[.)-]?\s*)?(?:F[ÓO]RMULA\s+LEGAL|TEXTO\s+SUSTITUTORIO|TEXTO\s+APROBADO)${B1}|^EL\s+CONGRESO\s+DE\s+LA\s+REP[ÚU]BLICA${B1}|^Ha\s+dado\s+la\s+Ley\s+siguiente`,
    "iu",
  );
  const EXPO_RE = new RegExp(String.raw`^(?:[IVX]+[.)-]?\s*|\d+[.)-]?\s*)?EXPOSICI[ÓO]N\s+DE\s+MOTIVOS${B1}`, "iu");

  const ART_NUM = String.raw`\d{1,4}(?:-[A-Za-z](?![\p{L}]))?(?:\.?\s?[°º])?(?:\.\d{1,3})*`;
  const ART_CONN = String.raw`(?:\s*,\s*(?:y\s+|e\s+)?|\s+(?:y|e|o|u|al|a|hasta)\s+)`;
  const ART_RE = new RegExp(
    `${B0}${String.raw`(art[ií]culos?|arts?\.)\s*(?:N(?:\.?\s*[°º]|ro\.?|o\.)\s*)?(`}${ART_NUM}(?:${ART_CONN}${ART_NUM})*)`,
    "giu",
  );
  const ART_TOK_RE = /(\d{1,4})(?:-([A-Za-z])(?![\p{L}]))?(?:\.?\s?[°º])?(?:\.\d{1,3})*/gu;
  const TP_RE = new RegExp(`${B0}${String.raw`art[ií]culo\s+([IVXL]{1,6})\s+del\s+T[ií]tulo\s+Preliminar`}${B1}`, "giu");

  const CTX_SKIP = new RegExp(
    String.raw`\(\s*Texto\s+(?:seg[uú]n|modificado|incorporado)|${B0}(?:anterior\s+Ley|texto\s+anterior|de\s+acuerdo\s+al\s+derogado)${B1}`,
    "iu",
  );
  const CTX_NEW = new RegExp(
    `${B0}(?:incorp[oó]r(?:a|an|ase|anse|ese|ense|ar|ó)|adici[oó]n(?:a|an|ase|anse|ese|ar|ó)|agr[eé]g(?:a|an|ase|anse|uese|ar|ó)|insert(?:a|an|ase|ese|ar|ó)|der[oó]g(?:a|an|ase|anse|uese|uense|ar|ó))${B1}`,
    "iu",
  );
  const PREFIX_RE =
    /^[\s,]*(?:(?:y\s+\d+[\w.-]*|numerales?\s+[\d.]+\)?|incisos?\s+[\w.]+\)?|literal(?:es)?\s+[a-zñ]\)?|p[aá]rrafos?(?:\s+[\d.]+)?|primer[oa]?|segund[oa]|tercer[oa]?|cuart[oa]|quint[oa]|[uú]ltimo)[\s,]*)*/iu;
  const DE_RE = /^(?:de\s+(?:la|las|los)\s+|del\s+|de\s+)/iu;
  const SELF_RE = new RegExp(
    String.raw`^(?:de(?:l|\s+la)?\s+presente\s+(?:ley|c[oó]digo|reglamento|texto|decreto|norma|proyecto|dispositivo|ordenanza|resoluci[oó]n|t[ií]tulo|cap[ií]tulo)|de\s+(?:esta|la\s+presente)\s+(?:ley|norma|ordenanza|constituci[oó]n)|de\s+este\s+(?:c[oó]digo|reglamento|decreto|t[ií]tulo|cap[ií]tulo|proyecto|dispositivo))${B1}`,
    "iu",
  );
  const EXTERNAL_RE = new RegExp(
    String.raw`^(?:de\s+(?:la|las|los|este|esta|su)\s+|del\s+|de\s+|al\s+|a\s+la\s+)?(?:Ley\s+(?:N(?:\.?\s*[°º]|ro\.?|o\.|\.)?\s*\d|Org[aá]nica|General|Marco|de|del|que|para|sobre|\d)|Decreto|D\.?\s?(?:S|L|U|Leg)\.?\s*(?:N|\d)|C[oó]digo|Resoluci[oó]n|R\.?\s?M\.?\s*(?:N|\d)|Ordenanza|Reglamento|Pacto|Convenci[oó]n|Convenio|Tratado|Estatuto|Texto\s+[UÚ]nico|TUO|Proyecto\s+de\s+Ley|Acuerdo|Directiva|Constituci[oó]n|Anexo|referid[oa]|citad[oa]|mencionad[oa]|Carta|ley\s+de\s+la\s+materia|norma${B1})`,
    "iu",
  );
  const WIDE_EXT_RE = /\b(?:Ley\s+N|Decreto\s+(?:Legislativo|Supremo|Ley|de\s+Urgencia)|C[oó]digo\s+|Reglamento\s+de|Texto\s+[UÚ]nico)/iu;
  const C1979_RE = /^\s*(?:Pol[ií]tica\s+)?(?:del\s+Per[uú]\s+)?de\s+19(?:79|33)\b/iu;
  const REPEAL_CTX = new RegExp(
    `${B0}${String.raw`(?:derogad[oa]s?|der[oó]g(?:a|ase|uese|uense|ó)|abrogad[oa]s?|reemplazad[oa]s?|sustituid[oa]s?|anterior|antigu[oa]|hasta\s+la\s+entrada\s+en\s+vigencia|vigente\s+hasta)`}${B1}`,
    "iu",
  );
  const AGENCY_CTX = new RegExp(
    `${B0}${String.raw`(?:ex|antes|antigu[oa]|anterior(?:mente)?|extint[oa]|extinguid[oa]|hoy|reemplaz\p{L}*|sustitu\p{L}*|fusi[oó]n|fusionad[oa]|absorb\p{L}*|absorci[oó]n|desactivad[oa]|transferid[oa]s?)`}${B1}`,
    "iu",
  );

  /* structure */

  function matchHeading(line) {
    let m = HDR_NUM_RE.exec(line);
    if (m) {
      let num = m[3].replace(/^0+(?=\d)/, "");
      const plain = !m[4] && !m[5];
      if (m[4]) num += `-${m[4].toUpperCase()}`;
      else if (m[5]) num += `-${fold(m[5]).toUpperCase()}`;
      return { num, int: plain ? Number(num) : null, quoted: Boolean(m[1]), idx: m[0].indexOf(m[2]) };
    }
    m = HDR_WORD_RE.exec(line);
    if (!m) return null;
    const idx = m[0].indexOf(m[2]);
    const w = fold(m[3]).toUpperCase().replace(/\s+/g, " ");
    if (ORDINALS.has(w)) {
      const n = ORDINALS.get(w);
      return { num: String(n), int: n, quoted: Boolean(m[1]), idx };
    }
    if (w === "UNICO") return { num: "UNICO", int: null, quoted: Boolean(m[1]), idx };
    const r = m[3].toUpperCase();
    if (/^X{0,2}(?:IX|IV|V?I{0,3})$/.test(r)) return { num: `TP-${r}`, int: null, quoted: Boolean(m[1]), idx };
    return null;
  }

  function quoteBalance(s) {
    let curly = 0;
    let straight = 0;
    for (const ch of s) {
      if (ch === "“" || ch === "«") curly++;
      else if (ch === "”" || ch === "»") curly--;
      else if (ch === '"') straight++;
    }
    return { curly, straight };
  }

  function parseStructure(text) {
    const lines = [];
    let pos = 0;
    while (pos <= text.length) {
      let nl = text.indexOf("\n", pos);
      if (nl === -1) nl = text.length;
      lines.push({ start: pos, end: nl, s: text.slice(pos, nl) });
      pos = nl + 1;
    }
    let formula = -1;
    const expos = [];
    const heads = [];
    const quoteSpans = [];
    let inQuote = false;
    let quoteStart = 0;
    for (const ln of lines) {
      const trimmed = ln.s.trim();
      if (!trimmed) continue;
      if (formula < 0 && FORMULA_RE.test(trimmed)) formula = ln.start;
      if (EXPO_RE.test(trimmed)) expos.push(ln.start);
      let quotedLine = inQuote;
      if (!inQuote && /^[\s>*_#]*[“"«]/.test(ln.s)) {
        quotedLine = true;
        const b = quoteBalance(ln.s);
        if (b.curly > 0 || (b.curly === 0 && b.straight % 2 === 1)) {
          inQuote = true;
          quoteStart = ln.start;
        } else quoteSpans.push([ln.start, ln.end]);
      } else if (inQuote) {
        const b = quoteBalance(ln.s);
        if (b.curly < 0 || b.straight % 2 === 1) {
          inQuote = false;
          quoteSpans.push([quoteStart, ln.end]);
        }
      }
      const h = matchHeading(ln.s);
      if (h) {
        heads.push({
          num: h.num,
          int: h.int,
          start: ln.start + h.idx,
          lineStart: ln.start,
          lineEnd: ln.end,
          quoted: quotedLine || h.quoted,
        });
      }
    }
    if (inQuote) quoteSpans.push([quoteStart, text.length]);

    let rs = 0;
    let re = text.length;
    if (formula >= 0) {
      rs = formula;
      const after = expos.find((p) => p > formula);
      if (after !== undefined) re = after;
    } else if (expos.length && expos[0] > 0 && heads.some((h) => !h.quoted && h.start < expos[0])) {
      re = expos[0];
    }
    const billHeads = heads.filter((h) => !h.quoted && h.start >= rs && h.start < re);
    const ints = billHeads.filter((h) => h.int !== null).map((h) => h.int);
    const minInt = ints.length ? Math.min(...ints) : 0;
    const maxInt = ints.length ? Math.max(...ints) : 0;
    return {
      lines,
      heads,
      billHeads,
      region: [rs, re],
      hasMarkers: formula >= 0 || expos.length > 0,
      firstExpo: expos.length ? expos[0] : -1,
      quoteSpans,
      minInt,
      maxInt,
      excerpt: minInt > 1,
      headSet: new Set(billHeads.map((h) => h.num)),
      headStarts: new Set(heads.map((h) => h.start)),
    };
  }

  const inSpans = (spans, p) => spans.some(([s, e]) => p >= s && p < e);
  const inRegion = (doc, p) => p >= doc.region[0] && p < doc.region[1];
  const sectionOf = (doc, p) => {
    if (!doc.hasMarkers) return "";
    if (inRegion(doc, p)) return "en la fórmula legal";
    if (doc.firstExpo >= 0 && p >= doc.firstExpo) return "en la exposición de motivos";
    return "";
  };

  /* findings */

  const CHECKS = ["", "Remisiones", "Normas derogadas", "Entidades", "Integridad interna", "Aritmética y tramos", "Riesgo legislativo", "Tribunal Constitucional"];
  const catOf = (check, sev) => {
    if (sev === "ok") return "vivas";
    if (check <= 2 || check === 7) return "citas";
    if (check === 3) return "entidades";
    return "estructura";
  };
  const cap = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s);
  const snapShort = () => {
    const [y, m, d] = STATE.generatedAt.split("-");
    return `${d}/${m}/${y}`;
  };
  const snapLong = () => {
    const [y, m, d] = STATE.generatedAt.split("-").map(Number);
    return `${d} de ${MONTHS[m - 1] ?? ""} de ${y}`;
  };
  const artLabel = (num) => {
    if (num.startsWith("TP-")) return `art. ${num.slice(3)} del Título Preliminar`;
    if (num === "UNICO") return "artículo único";
    return `art. ${num}`;
  };
  const lawLink = (law) => (law.url ? [{ label: `${law.short} en el SPIJ`, url: law.url }] : []);
  const isFem = (t) => /^(?:Constituci|Ley\b|Resoluci|Ordenanza|Directiva)/iu.test(t);
  const deN = (t) => (isFem(t) ? `de la ${t}` : `del ${t}`);
  const enN = (t) => (isFem(t) ? `en la ${t}` : `en el ${t}`);

  function add(ctx, f) {
    ctx.seq += 1;
    const item = { links: [], explain: "", fix: "", occ: 1, ...f, id: String(ctx.seq) };
    item.spans = item.spans || [[item.start, item.end]];
    item.cat = catOf(item.check, item.sev);
    ctx.findings.push(item);
    return item;
  }

  function addLive(ctx, key, f) {
    const prev = ctx.live.get(key);
    if (prev) {
      prev.spans.push([f.start, f.end]);
      prev.occ += 1;
      return;
    }
    ctx.live.set(key, add(ctx, { ...f, sev: "ok" }));
  }

  const clauseCtx = (text, s, e, n) => {
    const before = text.slice(Math.max(0, s - n), s).split(/[;\n]|\.\s/).pop();
    const after = text.slice(e, e + n).split(/[;\n]|\.\s/)[0];
    return `${before} ${after}`;
  };

  /* check 1: references to missing or repealed articles */

  function evalRef(law, num) {
    if (law.status === "repealed") return "lawRepealed";
    if (law.repealed.has(num)) return "repealed";
    if (law.arts.has(num)) return "ok";
    if (num.startsWith("TP-")) return law.tpMax && romanVal(num.slice(3)) > romanVal(law.tpMax) ? "missing" : "unverifiable";
    if (!law.complete) return "unverifiable";
    if (/^\d+$/.test(num)) return "missing";
    return Number.parseInt(num, 10) > law.maxNum ? "missing" : "unregistered";
  }

  function resolveTail(tail, abs) {
    const pm = PREFIX_RE.exec(tail);
    const off = pm ? pm[0].length : 0;
    const rest = tail.slice(off);
    const self = SELF_RE.exec(rest);
    if (self) return { kind: "self", len: off + self[0].length };
    if (DE_RE.test(rest)) {
      const near = tail.slice(0, 95);
      let best = null;
      for (const law of STATE.laws) {
        for (const re of law.res) {
          const m = re.exec(near);
          if (!m || m.index >= 60 || m.index < off) continue;
          if (!best || m.index < best.index || (m.index === best.index && m[0].length > best.len)) {
            best = { law, index: m.index, len: m[0].length, text: m[0] };
          }
        }
      }
      if (best) {
        const between = near.slice(off, best.index);
        const after = tail.slice(best.index + best.len, best.index + best.len + 40);
        const blocked =
          (/reglamento/iu.test(between) && !/reglamento/iu.test(best.text)) ||
          /\b(?:Decreto|Resoluci[oó]n|Ordenanza|Directiva|Acuerdo|Convenio|Tratado|Proyecto)\b/iu.test(between) ||
          (best.law.id === "CON-1993" && C1979_RE.test(after));
        if (blocked) return { kind: "external" };
        return { kind: "law", law: best.law, mStart: abs + best.index, mEnd: abs + best.index + best.len };
      }
    }
    if (EXTERNAL_RE.test(rest)) return { kind: "external" };
    return { kind: "bare" };
  }

  function reportLawRef(ctx, law, num, status, span, isNew) {
    const al = artLabel(num);
    const [start, end] = span;
    ctx.citedTc.push({ lawId: law.id, art: num, start, end });
    if (status === "ok") {
      addLive(ctx, `${law.id}|${num}`, {
        check: 1,
        kind: "liveRef",
        start,
        end,
        badge: "Viva · Referencia confirmada",
        title: `${cap(al)} ${deN(law.title)}`,
        explain: `Existe y está vigente en el texto consolidado del SPIJ (snapshot del ${snapShort()}).`,
        links: lawLink(law),
      });
      return;
    }
    if (isNew && status !== "lawRepealed") return;
    if (status === "unverifiable") {
      ctx.unverifiable.push({ label: `${al} ${deN(law.short)}`, start, end });
      return;
    }
    if (status === "missing") {
      const tp = num.startsWith("TP-");
      let explain = tp
        ? `El Título Preliminar de esta norma llega hasta el art. ${law.tpMax}.`
        : `El texto consolidado vigente del SPIJ termina en el art. ${law.maxNum}: ninguna disposición lleva el número ${num}.`;
      if (law.id === "CON-1993" && !tp) {
        explain += " Las remisiones por encima del art. 206 suelen arrastrar la numeración de la Constitución de 1979, que tenía 307 artículos.";
      }
      add(ctx, {
        check: 1,
        sev: "alta",
        kind: "missingArt",
        start,
        end,
        badge: "Alta · Artículo inexistente",
        title: `El ${al} no existe ${enN(law.title)}`,
        explain,
        fix: "Actualiza la remisión al artículo que hoy regula la materia en el texto vigente o corrige el número citado.",
        links: lawLink(law),
      });
      return;
    }
    if (status === "repealed") {
      add(ctx, {
        check: 1,
        sev: "alta",
        kind: "repealedArt",
        start,
        end,
        badge: "Alta · Remisión a artículo derogado",
        title: `El ${al} ${deN(law.title)} está derogado`,
        explain: "El SPIJ registra ese artículo como derogado: la remisión ya no tiene contenido normativo vigente.",
        fix: "Remite a la disposición vigente que regula la materia o suprime la remisión.",
        links: lawLink(law),
      });
      return;
    }
    if (status === "lawRepealed") {
      add(ctx, {
        check: 1,
        sev: "alta",
        kind: "repealedLawRef",
        start,
        end,
        badge: "Alta · Remisión a norma derogada",
        title: `Remite al ${al} ${deN(law.title)}, una norma derogada`,
        explain: law.replacedBy ? `La norma fue derogada. Hoy rige: ${law.replacedBy}.` : "El SPIJ registra la norma como derogada.",
        fix: "Cita la norma vigente que la reemplazó y verifica el artículo equivalente.",
        links: lawLink(law),
      });
      return;
    }
    add(ctx, {
      check: 1,
      sev: "media",
      kind: "unregisteredArt",
      start,
      end,
      badge: "Media · Artículo no registrado",
      title: `El ${al} no figura ${enN(law.title)}`,
      explain: `El snapshot del SPIJ registra el articulado del 1 al ${law.maxNum}, pero no un ${al}. Puede ser un artículo incorporado después del ${snapShort()} o un error de número.`,
      fix: "Confirma en el SPIJ que el artículo exista antes de citarlo.",
      links: lawLink(law),
    });
  }

  function cutTail(text, end) {
    const tail = text.slice(end, end + 115);
    const cut = tail.search(/[;\n]/);
    return cut >= 0 ? tail.slice(0, cut) : tail;
  }

  function checkCitations(ctx, doc) {
    const { text } = ctx;
    for (const m of text.matchAll(ART_RE)) {
      const start = m.index;
      if (doc.headStarts.has(start)) continue;
      const before = text.slice(Math.max(0, start - 55), start);
      if (CTX_SKIP.test(before) || /[“"«]\s*$/u.test(before)) continue;
      const isNew = CTX_NEW.test(text.slice(Math.max(0, start - 45), start));
      const plural = /s\.?$/i.test(m[1]);
      const listAt = start + m[0].length - m[2].length;
      const toks = [];
      for (const t of m[2].matchAll(ART_TOK_RE)) {
        const num = t[2] ? `${Number(t[1])}-${t[2].toUpperCase()}` : String(Number(t[1]));
        toks.push({ num, s: listAt + t.index, e: listAt + t.index + t[0].length });
        if (!plural) break;
      }
      if (!toks.length) continue;
      const end = start + m[0].length;
      const tail = cutTail(text, end);
      ctx.citations += toks.length;
      const res = resolveTail(tail, end);
      if (res.kind === "external") {
        ctx.outside += toks.length;
        continue;
      }
      if (res.kind === "law") {
        if (res.law.status === "repealed") ctx.covered.push([res.mStart, res.mEnd]);
        for (const t of toks) {
          const span = toks.length === 1 ? [start, res.mEnd] : [t.s, t.e];
          reportLawRef(ctx, res.law, t.num, evalRef(res.law, t.num), span, isNew);
        }
        continue;
      }
      if (res.kind === "bare" && WIDE_EXT_RE.test(text.slice(end, end + 140))) {
        ctx.outside += toks.length;
        continue;
      }
      ctx.internal.push({ kind: res.kind, toks, start, end: res.kind === "self" ? end + res.len : end, isNew });
    }
    for (const m of text.matchAll(TP_RE)) {
      const roman = m[1].toUpperCase();
      if (!/^X{0,2}(?:IX|IV|V?I{0,3})$/.test(roman)) continue;
      const start = m.index;
      const end = start + m[0].length;
      ctx.citations += 1;
      const res = resolveTail(cutTail(text, end), end);
      if (res.kind !== "law") {
        if (res.kind === "external") ctx.outside += 1;
        continue;
      }
      const num = `TP-${roman}`;
      const isNew = CTX_NEW.test(text.slice(Math.max(0, start - 45), start));
      reportLawRef(ctx, res.law, num, evalRef(res.law, num), [start, res.mEnd], isNew);
    }
  }

  /* check 2: repealed norms cited as in force */

  function checkRepealed(ctx) {
    const { text } = ctx;
    let n = 0;
    for (const rl of STATE.repealed) {
      for (const m of text.matchAll(rl.re)) {
        if (n >= 40) return;
        const s = m.index;
        const e = s + m[0].length;
        if (e === s || ctx.covered.some(([a, b]) => s < b && a < e)) continue;
        if (REPEAL_CTX.test(clauseCtx(text, s, e, 55))) continue;
        n += 1;
        const links = [];
        if (rl.url) links.push({ label: "Norma derogada en el SPIJ", url: rl.url });
        if (rl.newUrl) links.push({ label: "Norma vigente en el SPIJ", url: rl.newUrl });
        add(ctx, {
          check: 2,
          sev: "alta",
          kind: "repealedLaw",
          start: s,
          end: e,
          badge: "Alta · Norma derogada",
          title: `${rl.label}: norma derogada citada como vigente`,
          explain: rl.replacedBy ? `Esa norma está derogada. Hoy rige: ${rl.replacedBy}.` : "Esa norma está derogada.",
          fix: rl.replacedBy
            ? `Sustituye la referencia por ${rl.replacedBy} y verifica la numeración del artículo citado.`
            : "Sustituye la referencia por la norma vigente.",
          links,
        });
      }
    }
  }

  /* check 3: extinct or renamed public entities */

  function checkAgencies(ctx) {
    const { text } = ctx;
    let n = 0;
    for (const ag of STATE.agencies) {
      for (const m of text.matchAll(ag.re)) {
        const hit = m[0];
        if (!hit || (!/\s/.test(hit) && !/^[A-ZÑ]{3,}s?$/u.test(hit))) continue;
        const s = m.index;
        const e = s + hit.length;
        if (AGENCY_CTX.test(clauseCtx(text, s, e, 40))) continue;
        if (n >= 40) return;
        n += 1;
        add(ctx, {
          check: 3,
          sev: "media",
          kind: "staleAgency",
          start: s,
          end: e,
          badge: "Media · Entidad extinta o renombrada",
          title: `«${hit.replace(/\s+/g, " ")}» ya no existe con ese nombre`,
          explain: `${ag.note ? `${ag.note} ` : ""}Entidad vigente: ${ag.current}.`,
          fix: `Reemplaza la mención por ${ag.current} o precisa que se trata de una referencia histórica.`,
          links: ag.url ? [{ label: "Norma vigente en el SPIJ", url: ag.url }] : [],
        });
      }
    }
  }

  /* check 4: internal integrity of the pasted text */

  const PAREN_SEP = new Set([" ", "\t", "\u00a0", ",", ";", ":", '"', "“", "«", "["]);
  const isEnumCh = (c) => (c >= "0" && c <= "9") || (c >= "a" && c <= "z") || (c >= "A" && c <= "Z") || c === "ñ" || c === "Ñ" || c === ".";

  function parenIssue(s) {
    let depth = 0;
    let afterSep = true;
    let tok = 0;
    const opens = [];
    for (let i = 0; i < s.length; i++) {
      const c = s[i];
      if (c === "(") {
        depth += 1;
        opens.push(i);
        afterSep = true;
        tok = 0;
      } else if (c === ")") {
        if (depth === 0) {
          if (afterSep && tok >= 1 && tok <= 7) {
            afterSep = false;
            tok = 0;
          } else return { pos: i, open: false };
        } else {
          depth -= 1;
          opens.pop();
          afterSep = false;
          tok = 0;
        }
      } else if (PAREN_SEP.has(c)) {
        afterSep = true;
        tok = 0;
      } else if (afterSep && isEnumCh(c)) tok += 1;
      else {
        afterSep = false;
        tok = 0;
      }
    }
    return depth > 0 ? { pos: opens[opens.length - 1], open: true } : null;
  }

  function headSpan(h) {
    return [h.start, Math.min(h.lineEnd, h.start + 90)];
  }

  function checkStructure(ctx, doc) {
    const { text } = ctx;
    const byNum = new Map();
    for (const h of doc.billHeads) {
      const arr = byNum.get(h.num) || [];
      arr.push(h);
      byNum.set(h.num, arr);
    }
    for (const [num, arr] of byNum) {
      if (arr.length < 2) continue;
      const [s, e] = headSpan(arr[1]);
      add(ctx, {
        check: 4,
        sev: "alta",
        kind: "duplicateArt",
        start: s,
        end: e,
        spans: arr.map(headSpan),
        badge: "Alta · Artículo duplicado",
        title: `El ${artLabel(num)} aparece ${arr.length} veces`,
        explain: "Dos encabezados con el mismo número hacen ambigua cualquier remisión a ese artículo y desordenan la numeración siguiente.",
        fix: "Renumera el articulado de forma correlativa y actualiza las remisiones internas.",
      });
    }

    const full = !doc.excerpt && doc.billHeads.length >= 2;
    if (full) {
      const ints = [...new Set(doc.billHeads.filter((h) => h.int !== null).map((h) => h.int))].sort((a, b) => a - b);
      let gaps = 0;
      for (let i = 0; i + 1 < ints.length && gaps < 10; i++) {
        const a = ints[i];
        const b = ints[i + 1];
        if (b - a < 2) continue;
        gaps += 1;
        const h = doc.billHeads.find((x) => x.int === b);
        const [s, e] = headSpan(h);
        add(ctx, {
          check: 4,
          sev: "media",
          kind: "skippedArt",
          start: s,
          end: e,
          badge: "Media · Salto de numeración",
          title: `Del artículo ${a} se pasa al ${b} (${b - a === 2 ? `falta el ${a + 1}` : `faltan del ${a + 1} al ${b - 1}`})`,
          explain:
            "La numeración no es correlativa. Si un artículo se suprimió en comisión conviene dejar constancia; si no, las remisiones posteriores pueden apuntar al artículo equivocado.",
          fix: "Renumera el articulado de forma correlativa.",
        });
      }

      for (const r of ctx.internal) {
        if (inSpans(doc.quoteSpans, r.start)) continue;
        if (r.kind === "bare" && !inRegion(doc, r.start)) continue;
        for (const t of r.toks) {
          const [s, e] = r.toks.length === 1 ? [r.start, r.end] : [t.s, t.e];
          if (doc.headSet.has(t.num)) {
            if (r.kind === "self") {
              addLive(ctx, `self|${t.num}`, {
                check: 4,
                kind: "liveSelf",
                start: s,
                end: e,
                badge: "Viva · Remisión interna",
                title: `${cap(artLabel(t.num))} del propio texto`,
                explain: "El artículo citado existe en el articulado pegado.",
              });
            }
            continue;
          }
          if (r.isNew) continue;
          if (r.kind === "self") {
            add(ctx, {
              check: 4,
              sev: "alta",
              kind: "brokenSelfRef",
              start: s,
              end: e,
              badge: "Alta · Remisión interna rota",
              title: `Remite al ${artLabel(t.num)} de la presente ley, que no existe`,
              explain: `El articulado pegado tiene ${nWord(doc.billHeads.length, "artículo", "artículos")} y termina en el art. ${doc.maxInt}.`,
              fix: "Corrige el número de la remisión o incorpora el artículo que falta.",
            });
          } else if (/^\d+$/.test(t.num) && Number(t.num) > doc.maxInt) {
            add(ctx, {
              check: 4,
              sev: "media",
              kind: "dubiousSelfRef",
              start: s,
              end: e,
              badge: "Media · Remisión interna dudosa",
              title: `Remite al ${artLabel(t.num)} sin indicar norma, y el texto termina en el art. ${doc.maxInt}`,
              explain: "Sin una norma identificada, la remisión se entiende hecha al propio texto, que no tiene ese artículo.",
              fix: "Indica la norma de destino (por ejemplo, «de la Ley N.° …») o corrige el número.",
            });
          }
        }
      }
    }

    let pn = 0;
    for (const ln of doc.lines) {
      if (pn >= 20) break;
      if (!ln.s.includes("(") && !ln.s.includes(")")) continue;
      const p = parenIssue(ln.s);
      if (!p) continue;
      pn += 1;
      const at = ln.start + p.pos;
      add(ctx, {
        check: 4,
        sev: "media",
        kind: "unbalancedParen",
        start: at,
        end: at + 1,
        badge: p.open ? "Media · Paréntesis sin cerrar" : "Media · Paréntesis sin abrir",
        title: p.open ? "Se abre un paréntesis que no se cierra en el mismo párrafo" : "Se cierra un paréntesis que nunca se abrió",
        explain: "Los marcadores de lista como a), I) o 1.1) se ignoran. Un paréntesis desbalanceado suele delatar texto cortado o una remisión incompleta.",
        fix: p.open ? "Cierra el paréntesis o elimina la apertura sobrante." : "Elimina el cierre sobrante o agrega la apertura que falta.",
      });
    }

    const stack = [];
    let straight = -1;
    const qIssues = [];
    for (let i = 0; i < text.length; i++) {
      const c = text[i];
      if (c === "“" || c === "«") stack.push(i);
      else if (c === "”" || c === "»") {
        if (stack.length) stack.pop();
        else qIssues.push({ pos: i, open: false });
      } else if (c === '"') straight = straight < 0 ? i : -1;
    }
    for (const p of stack) qIssues.push({ pos: p, open: true });
    if (straight >= 0) qIssues.push({ pos: straight, open: true });
    qIssues.sort((a, b) => a.pos - b.pos);
    for (const q of qIssues.slice(0, 6)) {
      add(ctx, {
        check: 4,
        sev: "media",
        kind: "unbalancedQuote",
        start: q.pos,
        end: q.pos + 1,
        badge: q.open ? "Media · Comillas sin cerrar" : "Media · Comillas sin abrir",
        title: q.open ? "Se abren comillas que no se cierran" : "Se cierran comillas que nunca se abrieron",
        explain: "En una modificación legal, las comillas delimitan el texto nuevo: si quedan abiertas, no se sabe dónde termina la norma modificada.",
        fix: q.open ? "Cierra las comillas al final del texto citado." : "Elimina el cierre sobrante o agrega la apertura que falta.",
      });
    }
  }

  /* check 5: arithmetic contradictions and overlapping brackets (after PeLaw.Logic) */

  const NUMW = String.raw`\d+(?:[.,]\d+)?|una?|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|quince|veinte|cincuenta|cien`;
  const WORDNUM = new Map([
    ["un", 1],
    ["una", 1],
    ["uno", 1],
    ["dos", 2],
    ["tres", 3],
    ["cuatro", 4],
    ["cinco", 5],
    ["seis", 6],
    ["siete", 7],
    ["ocho", 8],
    ["nueve", 9],
    ["diez", 10],
    ["quince", 15],
    ["veinte", 20],
    ["cincuenta", 50],
    ["cien", 100],
  ]);
  const UIT_SRC = String.raw`(?:UIT|Unidad(?:es)?\s+Impositivas?\s+Tributarias?)`;
  const MODAL = String.raw`(?:(?:puede|podr[aá]|debe|deber[aá])\s+(?:ser\s+)?|(?:es|ser[aá]|ser)\s+)?`;
  const PAREN_NUM = String.raw`(?:\(\s*\d+(?:[.,]\d+)?\s*\)\s*)?`;
  const FLOOR_RE = new RegExp(
    String.raw`${B0}(?:(?:no|ni)\s+${MODAL}|en\s+ning[uú]n\s+caso\s+${MODAL}|nunca\s+${MODAL})(?:menor|inferior)(?:es)?\s+(?:de|a)\s+(?:la\s+suma\s+de\s+)?(${NUMW})\s*${PAREN_NUM}${UIT_SRC}${B1}|${B0}(?:como\s+)?m[ií]nim[oa]\s+(?:de\s+)?(${NUMW})\s*${PAREN_NUM}${UIT_SRC}${B1}`,
    "giu",
  );
  const CEIL_RE = new RegExp(
    String.raw`${B0}(?:(?:no|ni)\s+${MODAL}(?:mayor|superior)(?:es)?\s+(?:del?|al?)\s+|(?:no\s+(?:puede|podr[aá])\s+)?(?:exceder|superar)\s+(?:del?\s+|el\s+)?|como\s+m[aá]ximo\s+(?:el\s+)?|hasta\s+un\s+m[aá]ximo\s+del?\s+)(\d+(?:[.,]\d+)?)\s*(?:%|por\s+ciento)`,
    "giu",
  );
  const BASE_NOUN_RE = /^[^.;\n]{0,60}?(?:monto|oferta|contrato|valor|importe|ingresos|ventas|precio)/iu;
  const wordNum = (s) => {
    const k = fold(s);
    return WORDNUM.has(k) ? WORDNUM.get(k) : Number.parseFloat(k.replace(",", "."));
  };

  function penaltyCheck(ctx, block, base) {
    const floors = [];
    for (const m of block.matchAll(FLOOR_RE)) {
      const v = wordNum(m[1] ?? m[2]);
      if (v > 0) floors.push({ v, s: base + m.index, e: base + m.index + m[0].length });
    }
    if (!floors.length) return;
    const floor = floors.reduce((a, b) => (b.v > a.v ? b : a));
    const F = floor.v;
    const L = /contratos?\s+menores/iu.test(block) ? 8 : 0;
    const seen = new Set();
    for (const m of block.matchAll(CEIL_RE)) {
      const p = Number.parseFloat(m[1].replace(",", "."));
      if (!(p > 0 && p < 100) || seen.has(p)) continue;
      const after = block.slice(m.index + m[0].length, m.index + m[0].length + 90);
      if (!BASE_NOUN_RE.test(after)) continue;
      seen.add(p);
      const U = (100 * F) / p;
      if (U <= L) continue;
      const ex = L > 0 ? (L + U) / 2 : U / 2;
      const s = base + m.index;
      add(ctx, {
        check: 5,
        sev: "alta",
        kind: "impossibleRange",
        start: s,
        end: s + m[0].length,
        spans: [
          [s, s + m[0].length],
          [floor.s, floor.e],
        ],
        badge: "Alta · Rango imposible",
        title:
          L > 0
            ? `Multa imposible para montos de más de ${DECF.format(L)} UIT y menos de ${DECF.format(U)} UIT`
            : `Multa imposible para montos menores a ${DECF.format(U)} UIT`,
        explain: `El tope de ${DECF.format(p)} % no alcanza el piso de ${DECF.format(F)} UIT cuando el monto base es menor que ${DECF.format(U)} UIT. Con ${DECF.format(ex)} UIT, el tope es ${DECF.format((ex * p) / 100)} UIT y el piso ${DECF.format(F)} UIT: ninguna multa cumple ambas reglas.${L > 0 ? " Se excluyen los contratos menores (hasta 8 UIT), donde la norma permite bajar del piso." : ""} Comprobación aritmética determinista, en la línea de los teoremas PeLaw.Logic de leyes-pe.`,
        fix: "Declara qué límite prevalece cuando chocan o fija un piso proporcional al monto.",
      });
    }
  }

  const AMT = String.raw`(\d{1,3}(?:[.,\u00a0\u202f]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)(?:\s*(mil(?:l[oó]n|lones)?)(?![\p{L}]))?`;
  const UNIT = String.raw`(?:\s*(?:de\s+)?(conexiones|UIT|%|por\s+ciento|soles|hect[aá]reas|toneladas|TM|habitantes|usuarios|trabajadores|metros|km|d[ií]as|meses|a[nñ]os|horas)${B1})?`;
  const CUR = String.raw`(S\/\s*)?`;
  const INT_A = new RegExp(String.raw`${B0}de\s+${CUR}${AMT}${UNIT}\s+(?:a|hasta)\s+${CUR}${AMT}${UNIT}`, "giu");
  const INT_D = new RegExp(String.raw`${B0}entre\s+${CUR}${AMT}${UNIT}\s+y\s+${CUR}${AMT}${UNIT}`, "giu");
  const INT_B = new RegExp(String.raw`${B0}hasta\s+${CUR}${AMT}${UNIT}`, "giu");
  const INT_C = new RegExp(String.raw`${B0}(?:m[aá]s\s+de|mayor(?:es)?\s+(?:a|de)|superior(?:es)?\s+a)\s+${CUR}${AMT}${UNIT}`, "giu");
  const INT_E = new RegExp(String.raw`${B0}menos\s+de\s+${CUR}${AMT}${UNIT}`, "giu");
  const TIME_UNITS = new Set(["dias", "meses", "anos", "horas"]);
  const MONEY_UNITS = new Set(["uit", "%", "soles", ""]);
  const CLASS_CUE = /se\s+agrupan|se\s+clasifican|clasificaci[oó]n|categor[ií]a|estrato|tramo|escala|ventas|ingresos|facturaci[oó]n/iu;
  const CONSEQ_CUE = /multa|sanci[oó]n|pena\b/iu;

  function amount(raw, mult) {
    let s = String(raw).replace(/[\u00a0\u202f]/g, ",");
    if (/^\d{1,3}([.,])\d{3}(?:\1\d{3})*$/.test(s)) s = s.replace(/[.,]/g, "");
    else if (/^\d{1,3}(?:,\d{3})+\.\d+$/.test(s)) s = s.replace(/,/g, "");
    else if (/^\d{1,3}(?:\.\d{3})+,\d+$/.test(s)) s = s.replace(/\./g, "").replace(",", ".");
    else s = s.replace(",", ".");
    let v = Number.parseFloat(s);
    if (mult) v *= fold(mult).startsWith("mill") ? 1e6 : 1e3;
    return v;
  }
  const unitOf = (u, cur) => {
    const k = fold(u || "").replace(/\s+/g, " ");
    if (k === "por ciento") return "%";
    return k || (cur ? "soles" : "");
  };
  const isYear = (s) => /^(?:19|20)\d{2}$/.test(s);
  const fmtAmt = (v) => (v === Number.POSITIVE_INFINITY ? "sin tope" : DECF.format(v));

  function bracketCheck(ctx) {
    const { text } = ctx;
    const ivs = [];
    const taken = [];
    const push = (iv) => {
      if (!Number.isFinite(iv.lo) || Number.isNaN(iv.hi) || iv.lo > iv.hi) return;
      if (taken.some(([a, b]) => iv.s < b && a < iv.e)) return;
      taken.push([iv.s, iv.e]);
      ivs.push(iv);
    };
    for (const re of [INT_A, INT_D]) {
      for (const m of text.matchAll(re)) {
        const unit = unitOf(m[8] || m[4], m[1] || m[5]);
        if (!unit && !m[3] && !m[7] && isYear(m[2]) && isYear(m[6])) continue;
        const disp = (m[8] || m[4] || (m[1] || m[5] ? "S/" : "")).replace(/\s+/g, " ");
        push({ lo: amount(m[2], m[3]), hi: amount(m[6], m[7]), loInc: true, hiInc: true, unit, disp, s: m.index, e: m.index + m[0].length, raw: m[0] });
      }
    }
    for (const m of text.matchAll(INT_B)) {
      push({ lo: 0, hi: amount(m[2], m[3]), loInc: true, hiInc: true, unit: unitOf(m[4], m[1]), disp: m[4] || "", s: m.index, e: m.index + m[0].length, raw: m[0] });
    }
    for (const m of text.matchAll(INT_C)) {
      push({
        lo: amount(m[2], m[3]),
        hi: Number.POSITIVE_INFINITY,
        loInc: false,
        hiInc: false,
        unit: unitOf(m[4], m[1]),
        disp: m[4] || "",
        s: m.index,
        e: m.index + m[0].length,
        raw: m[0],
      });
    }
    for (const m of text.matchAll(INT_E)) {
      push({ lo: 0, hi: amount(m[2], m[3]), loInc: true, hiInc: false, unit: unitOf(m[4], m[1]), disp: m[4] || "", s: m.index, e: m.index + m[0].length, raw: m[0] });
    }
    if (ivs.length < 2) return;
    ivs.sort((a, b) => a.s - b.s);
    const clusters = [];
    let cur = [];
    for (const iv of ivs) {
      const prev = cur[cur.length - 1];
      if (prev && iv.s - prev.e <= 240 && (!iv.unit || !prev.unit || iv.unit === prev.unit)) cur.push(iv);
      else {
        if (cur.length > 1) clusters.push(cur);
        cur = [iv];
      }
    }
    if (cur.length > 1) clusters.push(cur);

    const has = (iv, x) => (x > iv.lo || (x === iv.lo && iv.loInc)) && (x < iv.hi || (x === iv.hi && iv.hiInc));
    let n = 0;
    for (const cl of clusters) {
      const withUnit = cl.find((iv) => iv.unit);
      const unit = withUnit?.unit ?? "";
      const s0 = cl[0].s;
      const lb = Math.max(text.lastIndexOf("\n", s0), text.lastIndexOf(". ", s0));
      const win = text.slice(Math.max(lb + 1, s0 - 250), cl[cl.length - 1].e + 40);
      if (TIME_UNITS.has(unit) && !CLASS_CUE.test(win)) continue;
      if (MONEY_UNITS.has(unit) && CONSEQ_CUE.test(win) && !CLASS_CUE.test(win)) continue;
      const uLabel = withUnit?.disp ? ` ${withUnit.disp.replace(/\s+/g, " ")}` : "";
      for (let i = 0; i < cl.length; i++) {
        for (let j = i + 1; j < cl.length; j++) {
          if (n >= 8) return;
          const a = cl[i];
          const b = cl[j];
          const lo = Math.max(a.lo, b.lo);
          const hi = Math.min(a.hi, b.hi);
          let title = "";
          if (lo < hi) title = `Dos tramos se superponen entre ${fmtAmt(lo)} y ${fmtAmt(hi)}${uLabel}`;
          else if (lo === hi && has(a, lo) && has(b, lo)) title = `${fmtAmt(lo)}${uLabel} encaja en dos tramos a la vez`;
          if (!title) continue;
          n += 1;
          add(ctx, {
            check: 5,
            sev: "alta",
            kind: "overlappingBrackets",
            start: b.s,
            end: b.e,
            spans: [
              [a.s, a.e],
              [b.s, b.e],
            ],
            badge: "Alta · Tramos superpuestos",
            title,
            explain: `«${a.raw.trim()}» y «${b.raw.trim()}» comparten ese valor. Si el tramo decide la categoría (y el monto), el texto no dice cuál aplica en el límite.`,
            fix: "Usa intervalos que no se toquen: «más de 40,000 hasta 100,000» o «de 40,001 a 100,000».",
          });
        }
      }
    }
  }

  function checkArithmetic(ctx, doc) {
    const { text } = ctx;
    const bounds = [...new Set(doc.heads.map((h) => h.lineStart))].filter((b) => b > 0).sort((a, b) => a - b);
    const cuts = [0, ...bounds, text.length];
    for (let i = 0; i + 1 < cuts.length; i++) {
      if (cuts[i + 1] > cuts[i]) penaltyCheck(ctx, text.slice(cuts[i], cuts[i + 1]), cuts[i]);
    }
    bracketCheck(ctx);
  }

  /* check 6: legislative risk signals */

  const RISK_SPEND = [
    new RegExp(`${B0}${String.raw`iniciativa\s+de\s+gasto`}${B1}`, "giu"),
    new RegExp(
      `${B0}${String.raw`exon[eé]r(?:a|an|ase|anse|ese|ense|ar)?${B1}[^.;]{0,160}?(?:restricci[oó]n(?:es)?|prohibici[oó]n(?:es)?|limitaci[oó]n(?:es)?|l[ií]mites?)${B1}[^.;]{0,200}?(?:presupuest\p{L}*|Leyes?\s+de\s+Presupuesto)`}`,
      "giu",
    ),
    new RegExp(`${B0}${String.raw`sin\s+demandar\s+recursos\s+adicionales`}${B1}`, "giu"),
  ];
  const RISK_STAFF = new RegExp(
    `${B0}${String.raw`(?:plazas?|remuneraci[oó]n(?:es)?|remunerativ[oa]s?|bonificaci[oó]n(?:es)?|escalas?\s+(?:salariales?|remunerativas?)|reajustes?|incrementos?\s+(?:salariales?|remunerativos?)|nombramientos?|nuevos?\s+cargos|contrataci[oó]n\s+de\s+personal|asignaci[oó]n\s+(?:econ[oó]mica|especial)|homologaci[oó]n)`}${B1}`,
    "iu",
  );
  const RISK_CONTRACT = new RegExp(
    `${B0}${String.raw`(?:modif[ií]c(?:a|an|ase|anse|uese|uense|ar)\p{L}*\s+(?:de\s+)?(?:los\s+|las\s+)?(?:t[eé]rminos\s+de\s+los\s+)?contratos?\s+(?:vigentes|suscritos|en\s+ejecuci[oó]n|celebrados)|adecuaci[oó]n\s+de\s+(?:los\s+)?contratos?\s+(?:vigentes|suscritos|en\s+ejecuci[oó]n)|contratos?\s+(?:vigentes|suscritos|en\s+ejecuci[oó]n|celebrados)\s+(?:se\s+adec[uú]an|deben\s+adecuarse|quedan\s+modificados|se\s+modifican|ser[aá]n\s+adecuados))`}${B1}`,
    "giu",
  );
  const CON_LINK = [{ label: "Constitución de 1993 en el SPIJ", url: `${SPIJ}H682678` }];
  const clip = (s, n) => {
    const t = s.replace(/\s+/g, " ").trim();
    return t.length > n ? `${t.slice(0, n).trimEnd()}…` : t;
  };

  function checkRisk(ctx, doc) {
    const { text } = ctx;
    const staff = RISK_STAFF.exec(text);
    if (staff) {
      let n = 0;
      for (const re of RISK_SPEND) {
        for (const m of text.matchAll(re)) {
          if (n >= 3) break;
          n += 1;
          const where = sectionOf(doc, m.index);
          add(ctx, {
            check: 6,
            sev: "media",
            kind: "spendingInitiative",
            start: m.index,
            end: m.index + m[0].length,
            spans: [
              [m.index, m.index + m[0].length],
              [staff.index, staff.index + staff[0].length],
            ],
            badge: "Media · Iniciativa de gasto",
            title: "Posible iniciativa de gasto: cláusula presupuestal junto a plazas o remuneraciones",
            explain: `El texto combina «${clip(m[0], 120)}»${where ? ` ${where}` : ""} con «${staff[0]}». Si la iniciativa es de congresistas, el art. 79 de la Constitución les prohíbe crear o aumentar gasto público, salvo en lo que se refiere a su presupuesto.`,
            fix: "Verifica el origen de la iniciativa y el informe del MEF; suprime la exoneración o condiciona la medida a la disponibilidad presupuestal del pliego, sin demandar recursos adicionales al Tesoro Público.",
            links: CON_LINK,
          });
        }
      }
    }
    let k = 0;
    for (const m of text.matchAll(RISK_CONTRACT)) {
      if (k >= 3) break;
      k += 1;
      const where = sectionOf(doc, m.index);
      add(ctx, {
        check: 6,
        sev: "media",
        kind: "contractModification",
        start: m.index,
        end: m.index + m[0].length,
        badge: "Media · Contratos vigentes",
        title: "La norma altera contratos ya celebrados",
        explain: `El texto dispone «${m[0].replace(/\s+/g, " ")}»${where ? ` ${where}` : ""}. El art. 62 de la Constitución establece que los términos contractuales no pueden ser modificados por leyes u otras disposiciones de cualquier clase.`,
        fix: "Limita la medida a contratos futuros o a la renegociación voluntaria entre las partes.",
        links: CON_LINK,
      });
    }
  }

  const TC_PROC_MAP = { AI: "PI", PI: "PI", I: "PI", AA: "PA", PA: "PA", HC: "PHC", PHC: "PHC", HD: "PHD", PHD: "PHD", AC: "PC", PC: "PC", CC: "PCC", PCC: "PCC", Q: "Q" };
  const TC_EXP_TEXT_RE = /\b(?:STC\s+|Exp(?:ediente)?\.?\s*(?:N\.?[°ºo]?\s*)?)?(\d{1,5})-(\d{4})-(PA|AA|PI|AI|PHC|HC|PC|AC|PHD|HD)(?:\/TC|-TC)?\b/giu;

  function normTcExp(numS, yrS, codeS) {
    const num = Number(numS);
    const yr = Number(yrS);
    const modern = TC_PROC_MAP[String(codeS || "").toUpperCase()];
    if (!num || yr < 1996 || yr > 2100 || !modern) return null;
    return `${String(num).padStart(5, "0")}-${String(yr).padStart(4, "0")}-${modern}`;
  }

  function checkTc(ctx) {
    const tc = STATE.tc || {};
    const byArt = tc.byArticle || {};
    const seen = new Set();
    for (const cite of ctx.citedTc) {
      const key = `${cite.lawId}:${cite.art}`;
      const hits = byArt[key];
      if (!Array.isArray(hits)) continue;
      for (const h of hits) {
        const ef = h.efecto || "";
        const isFull = ef === "expulsa_articulo" || ef === "expulsa_norma";
        const sev = isFull ? "alta" : "media";
        const kind = isFull ? "tcExpelledArt" : "tcPartialExpulsion";
        const badge = isFull ? "Alta · Expulsado por el TC" : "Media · Expulsión parcial del TC";
        const dedup = `${kind}:${h.id}:${cite.start}:${cite.end}`;
        if (seen.has(dedup)) continue;
        seen.add(dedup);
        const fraseTxt = h.frase ? ` (frase expulsada: «${h.frase}»)` : "";
        const links = h.url ? [{ label: `${h.cita} (documento TC)`, url: h.url }] : [];
        add(ctx, {
          check: 7,
          sev,
          kind,
          start: cite.start,
          end: cite.end,
          badge,
          title: `${h.cita} afecta ${cite.lawId} art. ${cite.art}`,
          explain: `El artículo citado registra ${(h.efectoLabel || "").toLowerCase()} en ${h.cita}${fraseTxt}, publicada en El Peruano el ${h.elPeruano || "sin fecha"}.`,
          fix: "Verifica la parte subsistente de la norma y evita remitir al extremo expulsado por el Tribunal Constitucional.",
          links,
        });
      }
    }
    const overruled = new Map((tc.overruledPrecedents || []).map((o) => [o.id, o]));
    if (overruled.size) {
      for (const m of ctx.text.matchAll(TC_EXP_TEXT_RE)) {
        const cid = normTcExp(m[1], m[2], m[3]);
        if (!cid || !overruled.has(cid)) continue;
        const o = overruled.get(cid);
        const start = m.index;
        const end = start + m[0].length;
        const dedup = `tcOverruledPrecedent:${cid}:${start}:${end}`;
        if (seen.has(dedup)) continue;
        seen.add(dedup);
        const part = o.partial ? "parcialmente " : "";
        add(ctx, {
          check: 7,
          sev: "media",
          kind: "tcOverruledPrecedent",
          start,
          end,
          badge: "Media · Precedente dejado sin efecto",
          title: `${o.cita} fue dejado sin efecto por ${o.byCita}`,
          explain: `El precedente citado fue dejado ${part}sin efecto por ${o.byCita} (${o.byPub || "sin fecha"}): ${o.scope || ""}.`,
          fix: `Actualiza el sustento jurisprudencial al criterio vigente de ${o.byCita}.`,
          links: [{ label: `${o.byCita} en leyes-pe`, url: `https://leyes-pe.crafter.ing/#tc-${o.byId}` }],
        });
      }
    }
  }

  /* engine */

  function lint(text) {
    const t0 = performance.now();
    const ctx = { text, findings: [], live: new Map(), internal: [], covered: [], unverifiable: [], citedTc: [], outside: 0, citations: 0, seq: 0 };
    const doc = parseStructure(text);
    if (text.trim()) {
      checkCitations(ctx, doc);
      checkRepealed(ctx);
      checkAgencies(ctx);
      checkStructure(ctx, doc);
      checkArithmetic(ctx, doc);
      checkRisk(ctx, doc);
      checkTc(ctx);
    }
    ctx.findings.sort((a, b) => SEV_RANK[a.sev] - SEV_RANK[b.sev] || a.start - b.start);
    const counts = { alta: 0, media: 0, ok: 0 };
    for (const f of ctx.findings) counts[f.sev] += 1;
    return {
      text,
      doc,
      findings: ctx.findings,
      unverifiable: ctx.unverifiable,
      outside: ctx.outside,
      citations: ctx.citations,
      counts,
      ms: performance.now() - t0,
    };
  }

  /* ui */

  const ui = {
    input: $("#lt-input"),
    anno: $("#lt-anno"),
    editor: $("#lt-editor"),
    list: $("#lt-list"),
    notes: $("#lt-notes"),
    count: $("#lt-count"),
    presets: $("#lt-presets"),
    presetNote: $("#lt-preset-note"),
    privacy: $("#lt-privacy"),
    legend: $("#lt-legend"),
    file: $("#lt-file"),
    upload: $("#lt-upload"),
    clear: $("#lt-clear"),
    viewEdit: $("#lt-view-edit"),
    viewAnno: $("#lt-view-anno"),
    copy: $("#lt-copy-md"),
    dl: $("#lt-dl-json"),
    mdBox: $("#lt-md-fallback"),
    mdTa: $("#lt-md-ta"),
    live: $("#lt-live"),
    tablist: $("#lt-tabs"),
    tabs: $$(".lt-tab"),
    k: { alta: $("#lt-k-alta"), media: $("#lt-k-media"), ok: $("#lt-k-ok"), ms: $("#lt-k-ms") },
  };
  if (!ui.input || !ui.list || !ui.anno) return;

  let last = null;
  let filter = "all";
  let view = "edit";
  let activePreset = "";
  let liveTimer = 0;
  let rafId = 0;
  let debTimer = 0;

  const FILTERS = {
    all: () => true,
    citas: (f) => f.cat === "citas" && f.check !== 7,
    tc: (f) => f.check === 7,
    entidades: (f) => f.cat === "entidades",
    estructura: (f) => f.cat === "estructura",
    vivas: (f) => f.cat === "vivas",
  };
  const STAT_WORDS = { alta: ["crítico", "críticos"], media: ["advertencia", "advertencias"], ok: ["cita viva", "citas vivas"] };
  const PRESET_SHORT = new Map([
    ["ley-32069", "Ley 32069"],
    ["pl-00721", "PL 00721"],
    ["dl-654", "D.L. 654"],
    ["ds-016-2024-jus", "D.S. 016"],
    ["pl-00040", "PL 00040-S"],
    ["ley-27785-tc", "Ley 27785 · TC"],
    ["limpio", "Limpio"],
  ]);
  const PRESET_ORDER = [...PRESET_SHORT.keys()];
  const presetRank = (id) => {
    const i = PRESET_ORDER.indexOf(id);
    return i < 0 ? PRESET_ORDER.length : i;
  };
  const msLabel = (ms) => (ms < 1 ? "< 1 ms" : `${Math.round(ms)} ms`);
  const presetById = (id) => STATE.presets.find((p) => p.id === id) || null;
  const absUrl = (u) => (u.startsWith("/") ? `https://leyes-pe.crafter.ing${u}` : u);

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }

  function linkEl(label, url, cls) {
    const a = el("a", cls, label);
    a.href = url;
    if (url.startsWith("https:")) {
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      const ar = el("span", "lt-ext", "↗");
      ar.setAttribute("aria-hidden", "true");
      a.append(" ", ar);
    }
    return a;
  }

  function toast(msg) {
    const t = $("#toast");
    if (!t) return;
    t.textContent = msg;
    t.classList.add("is-on");
    clearTimeout(toast.t);
    toast.t = setTimeout(() => t.classList.remove("is-on"), 2600);
  }

  function initTheme() {
    const btn = $("#theme-btn");
    if (!btn) return;
    const meta = $('meta[name="theme-color"]');
    const apply = (t) => {
      root.setAttribute("data-theme", t);
      btn.setAttribute("aria-pressed", String(t === "dark"));
      btn.setAttribute("aria-label", t === "dark" ? "Activar tema claro" : "Activar tema oscuro");
      if (meta) meta.setAttribute("content", t === "dark" ? "#121211" : "#FAF9F6");
    };
    apply(root.getAttribute("data-theme") === "dark" ? "dark" : "light");
    btn.addEventListener("click", () => {
      const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      apply(next);
      try {
        localStorage.setItem("leyes-theme", next);
      } catch {
        /* storage blocked: keep the theme for this visit only */
      }
    });
  }

  async function copyText(text) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.className = "lt-offscreen";
      document.body.append(ta);
      ta.select();
      let ok = false;
      try {
        ok = document.execCommand("copy");
      } catch {
        ok = false;
      }
      ta.remove();
      return ok;
    }
  }

  function snippet(text, s, e) {
    const ls = s === 0 ? 0 : text.lastIndexOf("\n", s - 1) + 1;
    let le = text.indexOf("\n", e);
    if (le === -1) le = text.length;
    const a = Math.max(ls, s - 70);
    const b = Math.max(e, Math.min(le, e + 70));
    const hitEnd = Math.min(e, s + 180);
    const flat = (x) => x.replace(/\s+/g, " ");
    return {
      pre: flat(`${a > ls ? "…" : ""}${text.slice(a, s)}`),
      hit: flat(`${text.slice(s, hitEnd)}${hitEnd < e ? "…" : ""}`),
      post: flat(`${text.slice(e, b)}${b < le ? "…" : ""}`),
    };
  }

  function indexLabel() {
    const base = `${nWord(STATE.laws.length, "norma", "normas")} del SPIJ (snapshot del ${snapShort()})`;
    if (STATE.source === "full") return `Índice: ${base}, cargado en tu navegador desde lint-index.json.`;
    if (STATE.loadError) {
      return `Índice integrado de respaldo: ${base}. El índice completo no está disponible; las citas a otras normas cuentan como fuera del índice.`;
    }
    return `Índice integrado de respaldo: ${base}. Cargando el índice completo…`;
  }

  /* rendering */

  function card(f, text) {
    const c = el("article", `lt-card lt-card--${f.sev}`);
    c.id = `lt-f-${f.id}`;
    c.dataset.fid = f.id;
    c.tabIndex = -1;
    const head = el("header", "lt-card-head");
    head.append(el("span", `lt-sev lt-sev--${f.sev}`, f.badge), el("span", "lt-card-c", `${f.check} · ${CHECKS[f.check]}`));
    const q = el("blockquote", "lt-snip");
    const p = el("p");
    const sn = snippet(text, f.start, f.end);
    p.append(sn.pre, el("mark", `lt-hit lt-hit--${f.sev}`, sn.hit), sn.post);
    q.append(p);
    c.append(head, el("h3", "lt-card-t", f.title), q);
    if (f.explain) c.append(el("p", "lt-card-x", f.explain));
    if (f.fix) {
      const fx = el("p", "lt-card-fix");
      fx.append(el("span", "lt-fix-k", "Sugerencia"), " ", f.fix);
      c.append(fx);
    }
    const foot = el("footer", "lt-card-foot");
    for (const l of f.links) {
      const u = safeUrl(l.url);
      if (u) foot.append(linkEl(l.label, u));
    }
    if (f.occ > 1) foot.append(el("span", "lt-occ", `${f.occ} menciones`));
    const go = el("button", "btn-text lt-goto", "Ver en el texto");
    go.type = "button";
    go.dataset.goto = f.id;
    foot.append(go);
    c.append(foot);
    return c;
  }

  function stateBox(cls, title, body) {
    const box = el("div", `lt-state ${cls}`);
    box.append(el("h3", "lt-state-t", title), el("p", "lt-state-p", body));
    return box;
  }

  function renderList() {
    const r = last;
    const frag = document.createDocumentFragment();
    if (!r.text.trim()) {
      frag.append(
        stateBox(
          "lt-state--idle",
          "Pega un texto o elige un ejemplo",
          "El diagnóstico aparece aquí mientras escribes: siete verificaciones deterministas contra el índice del SPIJ y fallos del Tribunal Constitucional, sin enviar nada a ningún servidor.",
        ),
      );
    } else {
      const items = r.findings.filter(FILTERS[filter] || FILTERS.all);
      const clean = r.counts.alta + r.counts.media === 0;
      if (clean && filter !== "vivas") {
        frag.append(
          stateBox(
            "lt-state--clean",
            "Sin errores detectados",
            `0 hallazgos en ${nWord(r.doc.billHeads.length, "artículo", "artículos")} y ${nWord(r.citations, "cita", "citas")}${r.counts.ok ? `: ${nWord(r.counts.ok, "referencia verificada viva", "referencias verificadas vivas")} contra el SPIJ` : ""}.`,
          ),
        );
      } else if (!items.length) {
        frag.append(stateBox("lt-state--empty", "Nada en esta categoría", "Prueba con la pestaña Todos para ver el resto del diagnóstico."));
      }
      for (const f of items.slice(0, MAX_CARDS)) frag.append(card(f, r.text));
      if (items.length > MAX_CARDS) {
        frag.append(el("p", "lt-more", `Se muestran ${MAX_CARDS} de ${fmt(items.length)} hallazgos. Descarga el JSON para verlos todos.`));
      }
    }
    ui.list.replaceChildren(frag);
  }

  function renderNotes() {
    const r = last;
    const ul = el("ul", "lt-notes-list");
    const li = (t) => ul.append(el("li", null, t));
    if (r?.text.trim()) {
      if (r.doc.excerpt) {
        li(`Fragmento detectado: el articulado empieza en el art. ${r.doc.minInt}. No se evalúan saltos de numeración ni remisiones internas.`);
      }
      if (r.unverifiable.length) {
        const labels = [...new Set(r.unverifiable.map((u) => u.label))];
        const more = labels.length > 6 ? `; y ${labels.length - 6} más` : "";
        li(`No verificable con el índice: ${labels.slice(0, 6).join("; ")}${more}. El snapshot no registra ese número; revísalo en el SPIJ.`);
      }
      if (r.outside) {
        li(`${nWord(r.outside, "remisión apunta", "remisiones apuntan")} a normas fuera del índice o sin norma identificable: no se evalúan.`);
      }
    }
    li(indexLabel());
    ui.notes.replaceChildren(ul);
  }

  function renderKpis(r) {
    const has = Boolean(r.text.trim());
    for (const k of ["alta", "media", "ok"]) {
      const n = r.counts[k];
      const [one, many] = STAT_WORDS[k];
      ui.k[k].replaceChildren(el("b", "lt-stat-n", fmt(n)), ` ${n === 1 ? one : many}`);
      ui.k[k].classList.toggle("is-zero", n === 0);
    }
    ui.k.ms.textContent = has ? msLabel(r.ms) : "0 ms";
    const arts = r.doc.billHeads.length;
    ui.count.textContent = `${fmt(arts)} ${arts === 1 ? "art." : "arts."} · ${nWord(r.citations, "cita", "citas")}`;
    ui.count.title = `${nWord(r.text.length, "carácter", "caracteres")} · ${nWord(arts, "artículo", "artículos")} · ${nWord(r.citations, "cita", "citas")}`;
    for (const t of ui.tabs) {
      const n = r.findings.filter(FILTERS[t.dataset.filter] || FILTERS.all).length;
      const badge = t.querySelector(".lt-tab-n");
      if (badge) badge.textContent = fmt(n);
    }
  }

  function collectMarks(findings) {
    const all = [];
    for (const f of findings) {
      for (const [s, e] of f.spans) {
        if (e > s) all.push({ s, e, sev: f.sev, fid: f.id, title: f.title, r: SEV_RANK[f.sev] });
      }
    }
    all.sort((a, b) => a.r - b.r || a.s - b.s);
    const placed = [];
    for (const m of all) {
      if (!placed.some((p) => m.s < p.e && p.s < m.e)) placed.push(m);
    }
    return placed.sort((a, b) => a.s - b.s);
  }

  function renderAnno() {
    const text = last ? last.text : "";
    const frag = document.createDocumentFragment();
    if (!text) {
      frag.append(el("span", "lt-anno-empty", "Sin texto. Pega un proyecto o elige un ejemplo."));
      ui.anno.replaceChildren(frag);
      return;
    }
    let pos = 0;
    for (const m of collectMarks(last.findings)) {
      if (m.s > pos) frag.append(text.slice(pos, m.s));
      const mk = el("mark", `lt-mark lt-mark--${m.sev}`, text.slice(m.s, m.e));
      mk.dataset.fid = m.fid;
      mk.tabIndex = 0;
      mk.title = m.title;
      frag.append(mk);
      pos = m.e;
    }
    if (pos < text.length) frag.append(text.slice(pos));
    frag.append("\n");
    ui.anno.replaceChildren(frag);
  }

  function announce() {
    clearTimeout(liveTimer);
    liveTimer = setTimeout(() => {
      if (!ui.live) return;
      if (!last?.text.trim()) {
        ui.live.textContent = "";
        return;
      }
      const c = last.counts;
      ui.live.textContent = `${nWord(c.alta, "hallazgo crítico", "hallazgos críticos")}, ${nWord(c.media, "advertencia", "advertencias")} y ${nWord(c.ok, "cita verificada viva", "citas verificadas vivas")}.`;
    }, 900);
  }

  function run() {
    last = lint(ui.input.value);
    renderKpis(last);
    renderList();
    renderNotes();
    if (view === "anno") renderAnno();
    announce();
  }

  function schedule() {
    if (ui.input.value.length > 80000) {
      clearTimeout(debTimer);
      debTimer = setTimeout(run, 160);
      return;
    }
    if (rafId) return;
    rafId = requestAnimationFrame(() => {
      rafId = 0;
      run();
    });
  }

  /* interactions */

  function flash(node) {
    node.classList.remove("is-target");
    requestAnimationFrame(() => {
      node.classList.add("is-target");
      setTimeout(() => node.classList.remove("is-target"), 1800);
    });
  }

  function setFilter(f) {
    filter = FILTERS[f] ? f : "all";
    for (const t of ui.tabs) {
      const on = t.dataset.filter === filter;
      t.setAttribute("aria-selected", String(on));
      t.tabIndex = on ? 0 : -1;
      if (on && t.id) ui.list.setAttribute("aria-labelledby", t.id);
    }
    if (last) renderList();
  }

  function setView(v) {
    view = v === "anno" ? "anno" : "edit";
    const anno = view === "anno";
    ui.viewEdit.setAttribute("aria-pressed", String(!anno));
    ui.viewAnno.setAttribute("aria-pressed", String(anno));
    const ratio = ui.input.scrollTop / Math.max(1, ui.input.scrollHeight);
    ui.input.hidden = anno;
    ui.anno.hidden = !anno;
    if (ui.legend) ui.legend.hidden = !anno;
    if (anno) {
      renderAnno();
      ui.anno.scrollTop = ratio * ui.anno.scrollHeight;
    }
  }

  function focusFinding(fid) {
    if (!/^\d+$/.test(String(fid))) return;
    let c = document.getElementById(`lt-f-${fid}`);
    if (!c) {
      setFilter("all");
      c = document.getElementById(`lt-f-${fid}`);
    }
    if (!c) return;
    c.scrollIntoView({ block: "nearest", behavior: reduceMQ.matches ? "auto" : "smooth" });
    c.focus({ preventScroll: true });
    flash(c);
  }

  function gotoText(fid) {
    if (!/^\d+$/.test(String(fid))) return;
    if (view !== "anno") setView("anno");
    const mk = ui.anno.querySelector(`mark[data-fid="${fid}"]`);
    if (!mk) return;
    mk.scrollIntoView({ block: "center", behavior: reduceMQ.matches ? "auto" : "smooth" });
    mk.focus({ preventScroll: true });
    flash(mk);
  }

  function renderPresets() {
    const frag = document.createDocumentFragment();
    const ordered = [...STATE.presets].sort((a, b) => presetRank(a.id) - presetRank(b.id));
    for (const p of ordered) {
      const b = el("button", p.id === "limpio" ? "lt-preset lt-preset--clean" : "lt-preset", PRESET_SHORT.get(p.id) || p.label.split(" · ")[0]);
      b.type = "button";
      b.dataset.preset = p.id;
      b.title = p.tag ? `${p.label} · ${p.tag}` : p.label;
      b.setAttribute("aria-pressed", String(p.id === activePreset));
      frag.append(b);
    }
    ui.presets.replaceChildren(frag);
  }

  function setActivePreset(id) {
    const p = presetById(id);
    activePreset = p ? p.id : "";
    for (const b of $$(".lt-preset", ui.presets)) b.setAttribute("aria-pressed", String(b.dataset.preset === activePreset));
    if (ui.presetNote) {
      const frag = document.createDocumentFragment();
      const parts = [];
      if (p) {
        frag.append(el("span", "sr-only", `Ejemplo cargado: ${p.label}. `));
        if (p.url) {
          const label = p.url.includes("spij") ? "Texto oficial en el SPIJ" : "Expediente en el Congreso";
          frag.append(linkEl(label, p.url));
          parts.push(label);
        }
        if (p.note) {
          if (parts.length) frag.append(" · ");
          frag.append(p.noteUrl ? linkEl(p.note, p.noteUrl) : p.note);
          parts.push(p.note);
        }
        if (!parts.length) frag.append(p.label);
      }
      ui.presetNote.replaceChildren(frag);
      ui.presetNote.title = p ? [p.label, ...parts].join(" · ") : "";
      ui.presetNote.hidden = !p;
      if (ui.privacy) ui.privacy.hidden = Boolean(p);
    }
    try {
      const url = new URL(location.href);
      if (p) url.searchParams.set("p", p.id);
      else url.searchParams.delete("p");
      history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`);
    } catch {
      /* history unavailable (file:// or sandboxed frame) */
    }
  }

  function loadPreset(id) {
    const p = presetById(id);
    if (!p) return;
    ui.input.value = p.text;
    ui.input.scrollTop = 0;
    setActivePreset(p.id);
    run();
    ui.anno.scrollTop = 0;
  }

  async function readFile(file) {
    if (!file) return;
    if (file.size > MAX_FILE) {
      toast("El archivo supera 2 MB. Pega solo el texto del proyecto.");
      return;
    }
    if (!/\.(?:txt|md|markdown)$/i.test(file.name) && !/^text\//.test(file.type)) {
      toast("Formato no admitido: sube un archivo .txt o .md.");
      return;
    }
    try {
      const raw = await file.text();
      ui.input.value = raw.replace(/^\uFEFF/, "").replace(/\r\n?/g, "\n");
      ui.input.scrollTop = 0;
      setActivePreset("");
      run();
      toast(`Archivo cargado: ${file.name} (${nWord(ui.input.value.length, "carácter", "caracteres")}). Se procesó solo en tu navegador.`);
    } catch {
      toast("No se pudo leer el archivo.");
    }
  }

  function toMarkdown(r) {
    const L = ["# Reporte del linter legislativo de leyes-pe", ""];
    L.push(`- Fecha: ${new Date().toISOString().slice(0, 10)}`);
    const p = presetById(activePreset);
    if (p) L.push(`- Ejemplo: ${p.label}${p.url ? ` (${absUrl(p.url)})` : ""}`);
    L.push(
      `- Texto auditado: ${nWord(r.text.length, "carácter", "caracteres")} · ${nWord(r.doc.billHeads.length, "artículo", "artículos")} · ${nWord(r.citations, "cita", "citas")}`,
    );
    L.push(`- ${indexLabel()}`);
    L.push(
      `- Resultado: ${nWord(r.counts.alta, "hallazgo crítico", "hallazgos críticos")} · ${nWord(r.counts.media, "advertencia", "advertencias")} · ${nWord(r.counts.ok, "cita verificada viva", "citas verificadas vivas")} · auditado en ${msLabel(r.ms)}`,
    );
    const groups = [
      ["alta", "Hallazgos críticos"],
      ["media", "Advertencias"],
      ["ok", "Citas verificadas vivas"],
    ];
    for (const [sev, h] of groups) {
      const items = r.findings.filter((f) => f.sev === sev);
      if (!items.length) continue;
      L.push("", `## ${h} (${items.length})`, "");
      items.forEach((f, i) => {
        const sn = snippet(r.text, f.start, f.end);
        L.push(`${i + 1}. **${f.badge}**: ${f.title}`);
        L.push(`   > ${`${sn.pre}${sn.hit}${sn.post}`.trim()}`);
        if (sev !== "ok" && f.explain) L.push(`   ${f.explain}`);
        if (f.fix) L.push(`   Sugerencia: ${f.fix}`);
        for (const l of f.links) {
          const u = safeUrl(l.url);
          if (u) L.push(`   Fuente: [${l.label}](${absUrl(u)})`);
        }
      });
    }
    if (r.doc.excerpt || r.unverifiable.length || r.outside) {
      L.push("", "## Notas", "");
      if (r.doc.excerpt) L.push(`- Fragmento: el articulado empieza en el art. ${r.doc.minInt}; no se evalúan saltos ni remisiones internas.`);
      if (r.unverifiable.length) L.push(`- No verificable con el índice: ${[...new Set(r.unverifiable.map((u) => u.label))].join("; ")}.`);
      if (r.outside) L.push(`- ${nWord(r.outside, "remisión", "remisiones")} a normas fuera del índice o sin norma identificable.`);
    }
    L.push("", "---", `Generado en el navegador con ${SITE}: determinista, sin servidores. Información técnica; no constituye dictamen ni asesoría legal.`);
    return L.join("\n");
  }

  function toJSON(r) {
    return JSON.stringify(
      {
        tool: "leyes-pe lint",
        url: SITE,
        generated_at: new Date().toISOString(),
        index: { source: STATE.source === "full" ? "lint-index.json" : "fallback", snapshot: STATE.generatedAt, laws: STATE.laws.length },
        preset: activePreset || null,
        elapsed_ms: Math.round(r.ms * 100) / 100,
        summary: {
          critical: r.counts.alta,
          warnings: r.counts.media,
          live_citations: r.counts.ok,
          articles: r.doc.billHeads.length,
          citations: r.citations,
          excerpt: r.doc.excerpt,
          out_of_index: r.outside,
        },
        findings: r.findings.map((f) => ({
          id: f.id,
          check: f.check,
          category: f.cat,
          severity: f.sev,
          kind: f.kind,
          label: f.badge,
          title: f.title,
          quote: r.text.slice(f.start, f.end),
          start: f.start,
          end: f.end,
          occurrences: f.occ,
          explanation: f.explain,
          suggestion: f.fix,
          links: f.links.map((l) => ({ label: l.label, url: absUrl(l.url) })),
        })),
        not_verifiable: r.unverifiable.map((u) => ({ label: u.label, quote: r.text.slice(u.start, u.end), start: u.start, end: u.end })),
        input_text: r.text,
      },
      null,
      2,
    );
  }

  async function onCopy() {
    if (!last?.text.trim()) {
      toast("No hay texto que auditar todavía.");
      return;
    }
    const md = toMarkdown(last);
    const ok = await copyText(md);
    if (ok) {
      if (ui.mdBox) ui.mdBox.hidden = true;
      const lbl = ui.copy.querySelector(".lt-ghost-l") || ui.copy;
      if (!ui.copy.dataset.label) ui.copy.dataset.label = lbl.textContent;
      lbl.textContent = "Copiado";
      ui.copy.classList.add("is-done");
      clearTimeout(onCopy.t);
      onCopy.t = setTimeout(() => {
        lbl.textContent = ui.copy.dataset.label;
        ui.copy.classList.remove("is-done");
      }, 1800);
      toast("Reporte en Markdown copiado al portapapeles.");
      return;
    }
    if (ui.mdBox && ui.mdTa) {
      ui.mdTa.value = md;
      ui.mdBox.hidden = false;
      ui.mdTa.focus();
      ui.mdTa.select();
    }
    toast("El navegador bloqueó el portapapeles: el reporte quedó seleccionado abajo.");
  }

  function onDownload() {
    if (!last?.text.trim()) {
      toast("No hay texto que auditar todavía.");
      return;
    }
    const blob = new Blob([toJSON(last)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `leyes-pe-lint-${new Date().toISOString().slice(0, 10)}.json`;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
    toast("Reporte JSON descargado.");
  }

  function onTabKey(ev) {
    const i = ui.tabs.indexOf(document.activeElement);
    if (i < 0) return;
    const n = ui.tabs.length;
    let j = -1;
    if (ev.key === "ArrowRight") j = (i + 1) % n;
    else if (ev.key === "ArrowLeft") j = (i - 1 + n) % n;
    else if (ev.key === "Home") j = 0;
    else if (ev.key === "End") j = n - 1;
    if (j < 0) return;
    ev.preventDefault();
    ui.tabs[j].focus();
    setFilter(ui.tabs[j].dataset.filter);
  }

  function bind() {
    ui.input.addEventListener("input", () => {
      if (activePreset) {
        const p = presetById(activePreset);
        if (!p || p.text !== ui.input.value) setActivePreset("");
      }
      schedule();
    });
    ui.presets.addEventListener("click", (ev) => {
      const b = ev.target.closest(".lt-preset");
      if (b) loadPreset(b.dataset.preset);
    });
    ui.upload?.addEventListener("click", () => ui.file?.click());
    ui.file?.addEventListener("change", () => {
      readFile(ui.file.files?.[0]);
      ui.file.value = "";
    });
    ui.clear?.addEventListener("click", () => {
      ui.input.value = "";
      setActivePreset("");
      setView("edit");
      run();
      ui.input.focus();
    });
    ui.viewEdit?.addEventListener("click", () => {
      setView("edit");
      ui.input.focus({ preventScroll: true });
    });
    ui.viewAnno?.addEventListener("click", () => setView("anno"));
    ui.tablist?.addEventListener("click", (ev) => {
      const t = ev.target.closest(".lt-tab");
      if (t) setFilter(t.dataset.filter);
    });
    ui.tablist?.addEventListener("keydown", onTabKey);
    ui.anno.addEventListener("click", (ev) => {
      const mk = ev.target.closest("mark[data-fid]");
      if (mk) focusFinding(mk.dataset.fid);
    });
    ui.anno.addEventListener("keydown", (ev) => {
      if (ev.key !== "Enter" && ev.key !== " ") return;
      const mk = ev.target.closest("mark[data-fid]");
      if (!mk) return;
      ev.preventDefault();
      focusFinding(mk.dataset.fid);
    });
    ui.list.addEventListener("click", (ev) => {
      const b = ev.target.closest(".lt-goto");
      if (b) gotoText(b.dataset.goto);
    });
    ui.copy?.addEventListener("click", onCopy);
    ui.dl?.addEventListener("click", onDownload);
    if (ui.editor) {
      const hasFiles = (ev) => Array.from(ev.dataTransfer?.types ?? []).includes("Files");
      ui.editor.addEventListener("dragover", (ev) => {
        if (!hasFiles(ev)) return;
        ev.preventDefault();
        ui.editor.classList.add("is-drop");
      });
      ui.editor.addEventListener("dragleave", () => ui.editor.classList.remove("is-drop"));
      ui.editor.addEventListener("drop", (ev) => {
        if (!hasFiles(ev)) return;
        ev.preventDefault();
        ui.editor.classList.remove("is-drop");
        readFile(ev.dataTransfer.files[0]);
      });
    }
  }

  function updateStats() {
    const map = [
      ["laws_total", STATE.stats.laws],
      ["articles_total", STATE.stats.articles],
      ["articles_repealed", STATE.stats.repealed],
    ];
    for (const [k, v] of map) {
      for (const n of $$(`[data-k="${k}"]`)) n.textContent = fmt(v);
    }
    for (const n of $$('[data-k="snapshot_date"]')) n.textContent = snapLong();
    for (const n of $$('[data-k="snapshot_short"]')) n.textContent = snapShort();
    for (const n of $$('[data-lt="agencies"]')) n.textContent = fmt(STATE.stats.agencies);
  }

  function warm() {
    lint(STATE.presets.map((p) => p.text).join("\n\n"));
  }

  async function loadIndex() {
    const src = app.dataset.src || "/lint-index.json";
    if (!/^\/(?!\/)[\w./?=&-]*$/.test(src)) return;
    try {
      const res = await fetch(src, { credentials: "same-origin" });
      if (!res.ok) throw new Error(String(res.status));
      const raw = await res.json();
      const prev = presetById(activePreset);
      const wasPreset = Boolean(prev) && prev.text === ui.input.value;
      if (!raw || typeof raw !== "object" || !applyIndex(raw, "full")) throw new Error("lint-index.json: unexpected shape");
      warm();
      renderPresets();
      updateStats();
      const now = presetById(activePreset);
      if (wasPreset && now) ui.input.value = now.text;
      if (wanted && !activePreset && !ui.input.value.trim() && presetById(wanted)) {
        loadPreset(wanted);
        return;
      }
      setActivePreset(now ? now.id : "");
      run();
    } catch {
      STATE.loadError = true;
      if (last) renderNotes();
    }
  }

  initTheme();
  applyIndex(FALLBACK, "fallback");
  renderPresets();
  bind();
  setFilter("all");
  run();
  const qParams = new URLSearchParams(location.search);
  const wanted = qParams.get("p") || qParams.get("preset");
  loadIndex();
  setTimeout(() => {
    warm();
    if (wanted && presetById(wanted)) loadPreset(wanted);
    else if (ui.input.value) run();
  }, 0);
})();
