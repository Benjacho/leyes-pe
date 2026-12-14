import PeLaw.Kernel
import PeLaw.Data.D00
import PeLaw.Data.D01
import PeLaw.Data.D02
import PeLaw.Data.D04
import PeLaw.Data.D06
import PeLaw.Data.D07

namespace PeLaw.Faults.F03
open PeLaw
open PeLaw.Data.D00
open PeLaw.Data.D01
open PeLaw.Data.D02
open PeLaw.Data.D04
open PeLaw.Data.D06
open PeLaw.Data.D07

/-- duplicateArt in DL-635 Art. 189-B: Duplicate article designation '189-B' (3 occurrences) in DL-635 -/
def ev_F_5d4b03c12f : Evidence := Evidence.duplicateArt law_DL_635 "189-B"
theorem fault_F_5d4b03c12f_ok : ev_F_5d4b03c12f.check = true := by decide +kernel
theorem fault_F_5d4b03c12f_holds : ev_F_5d4b03c12f.Holds := Evidence.check_sound fault_F_5d4b03c12f_ok

/-- duplicateArt in DL-635 Art. 220: Duplicate article designation '220' (3 occurrences) in DL-635 -/
def ev_F_bb90560ed3 : Evidence := Evidence.duplicateArt law_DL_635 "220"
theorem fault_F_bb90560ed3_ok : ev_F_bb90560ed3.check = true := by decide +kernel
theorem fault_F_bb90560ed3_holds : ev_F_bb90560ed3.Holds := Evidence.check_sound fault_F_bb90560ed3_ok

/-- duplicateArt in DL-635 Art. 296: Duplicate article designation '296' (3 occurrences) in DL-635 -/
def ev_F_9540dce6ed : Evidence := Evidence.duplicateArt law_DL_635 "296"
theorem fault_F_9540dce6ed_ok : ev_F_9540dce6ed.check = true := by decide +kernel
theorem fault_F_9540dce6ed_holds : ev_F_9540dce6ed.Holds := Evidence.check_sound fault_F_9540dce6ed_ok

/-- duplicateArt in DL-635 Art. 319: Duplicate article designation '319' (3 occurrences) in DL-635 -/
def ev_F_e668c60131 : Evidence := Evidence.duplicateArt law_DL_635 "319"
theorem fault_F_e668c60131_ok : ev_F_e668c60131.check = true := by decide +kernel
theorem fault_F_e668c60131_holds : ev_F_e668c60131.Holds := Evidence.check_sound fault_F_e668c60131_ok

/-- duplicateArt in DL-635 Art. UNICO: Duplicate article designation 'UNICO' (2 occurrences) in DL-635 -/
def ev_F_be3aa1009e : Evidence := Evidence.duplicateArt law_DL_635 "UNICO"
theorem fault_F_be3aa1009e_ok : ev_F_be3aa1009e.check = true := by decide +kernel
theorem fault_F_be3aa1009e_holds : ev_F_be3aa1009e.Holds := Evidence.check_sound fault_F_be3aa1009e_ok

/-- skippedArt in DL-635 Art. 317: Skipped article number 318 between Art. 317 and Art. 319 in DL-635 -/
def ev_F_fb9de31d6c : Evidence := Evidence.skippedArt law_DL_635 327 329 "317" "319" "318"
theorem fault_F_fb9de31d6c_ok : ev_F_fb9de31d6c.check = true := by decide +kernel
theorem fault_F_fb9de31d6c_holds : ev_F_fb9de31d6c.Holds := Evidence.check_sound fault_F_fb9de31d6c_ok

/-- staleAgency in DS-021-2019-JUS Art. 29: Obsolete institution 'OSCE' cited in live Art. 29 of DS-021-2019-JUS. Reemplazado por el OECE bajo la Ley N.° 32069 (vigente desde 2025) -/
def ev_F_634d8cca9a : Evidence := Evidence.staleAgency "Supervisor de las Contrataciones del Estado (" "OSCE" ")" "Supervisor de las Contrataciones del Estado (OSCE)" "Artículo 29.- Información que debe publicar el Organismo " "" "Artículo 29.- Información que debe publicar el Organismo Supervisor de las Contrataciones del Estado (OSCE)"
theorem fault_F_634d8cca9a_ok : ev_F_634d8cca9a.check = true := by decide +kernel
theorem fault_F_634d8cca9a_holds : ev_F_634d8cca9a.Holds := Evidence.check_sound fault_F_634d8cca9a_ok

/-- staleAgency in LEY-26497 Art. 12: Obsolete institution 'Consejo Nacional de la Magistratura' cited in live Art. 12 of LEY-26497. Reemplazado por la Junta Nacional de Justicia (Ley N.° 30904, 2019) -/
def ev_F_63f468a43b : Evidence := Evidence.staleAgency "ivil sólo puede ser removido por acuerdo del " "Consejo Nacional de la Magistratura" " y en virtud de la comisión de actos que, a s" "ivil sólo puede ser removido por acuerdo del Consejo Nacional de la Magistratura y en virtud de la comisión de actos que, a s" "Artículo 12.- El Jefe del Registro Nacional de Identificación y Estado C" "u juicio constituyan falta grave. Se considera falta grave a título enunciativo más no limitativo, la comisión de actos que comprometan la dignidad del cargo o la desmerezcan en el concepto público." "Artículo 12.- El Jefe del Registro Nacional de Identificación y Estado Civil sólo puede ser removido por acuerdo del Consejo Nacional de la Magistratura y en virtud de la comisión de actos que, a su juicio constituyan falta grave. Se considera falta grave a título enunciativo más no limitativo, la comisión de actos que comprometan la dignidad del cargo o la desmerezcan en el concepto público."
theorem fault_F_63f468a43b_ok : ev_F_63f468a43b.check = true := by decide +kernel
theorem fault_F_63f468a43b_holds : ev_F_63f468a43b.Holds := Evidence.check_sound fault_F_63f468a43b_ok

/-- staleAgency in LEY-26859 Art. 113: Obsolete institution 'Consejo Nacional de la Magistratura' cited in live Art. 113 of LEY-26859. Reemplazado por la Junta Nacional de Justicia (Ley N.° 30904, 2019) -/
def ev_F_d992f68230 : Evidence := Evidence.staleAgency "os miembros del Tribunal Constitucional, del " "Consejo Nacional de la Magistratura" ", del Poder Judicial, del Ministerio Público," "os miembros del Tribunal Constitucional, del Consejo Nacional de la Magistratura, del Poder Judicial, del Ministerio Público," "b) L" " de los organismos integrantes del Sistema Electoral y el Defensor del Pueblo;" "b) Los miembros del Tribunal Constitucional, del Consejo Nacional de la Magistratura, del Poder Judicial, del Ministerio Público, de los organismos integrantes del Sistema Electoral y el Defensor del Pueblo;"
theorem fault_F_d992f68230_ok : ev_F_d992f68230.check = true := by decide +kernel
theorem fault_F_d992f68230_holds : ev_F_d992f68230.Holds := Evidence.check_sound fault_F_d992f68230_ok

/-- staleAgency in LEY-27287 Art. 260: Obsolete institution 'CONASEV' cited in live Art. 260 of LEY-27287. Renombrada Superintendencia del Mercado de Valores - SMV (Ley N.° 29782, 2011) -/
def ev_F_1af6b3a1ee : Evidence := Evidence.staleAgency "egistro Público del Mercado de Valores de la " "CONASEV" ", se observará en cuanto a las condiciones pa" "egistro Público del Mercado de Valores de la CONASEV, se observará en cuanto a las condiciones pa" "Para los Certificados de Suscripción Preferente emitidos por sociedades cuyas Acciones u Obligaciones convertibles se encuentren inscritos en el R" "ra su emisión y negociación prefentemente la Ley del Mercado de Valores; mientras que para los Certificados de Suscripción Preferente emitidos por sociedades no inscritas en el mencionado Registro, se observará preferentemente para esos fines la Ley General de Sociedades." "Para los Certificados de Suscripción Preferente emitidos por sociedades cuyas Acciones u Obligaciones convertibles se encuentren inscritos en el Registro Público del Mercado de Valores de la CONASEV, se observará en cuanto a las condiciones para su emisión y negociación prefentemente la Ley del Mercado de Valores; mientras que para los Certificados de Suscripción Preferente emitidos por sociedades no inscritas en el mencionado Registro, se observará preferentemente para esos fines la Ley General de Sociedades."
theorem fault_F_1af6b3a1ee_ok : ev_F_1af6b3a1ee.check = true := by decide +kernel
theorem fault_F_1af6b3a1ee_holds : ev_F_1af6b3a1ee.Holds := Evidence.check_sound fault_F_1af6b3a1ee_ok

/-- staleAgency in LEY-27337 Art. 154: Obsolete institution 'PROMUDEH' cited in live Art. 154 of LEY-27337. Renombrado MIMDES (2002) y luego MIMP (2012) -/
def ev_F_844abd2dea : Evidence := Evidence.staleAgency "La Policía Nacional coordina con " "PROMUDEH" " y con las instituciones de bienestar familia" "La Policía Nacional coordina con PROMUDEH y con las instituciones de bienestar familia" "" "r debidamente autorizadas por éste, la capacitación del personal que desempeñará las funciones propias de la Policía especializada." "La Policía Nacional coordina con PROMUDEH y con las instituciones de bienestar familiar debidamente autorizadas por éste, la capacitación del personal que desempeñará las funciones propias de la Policía especializada."
theorem fault_F_844abd2dea_ok : ev_F_844abd2dea.check = true := by decide +kernel
theorem fault_F_844abd2dea_holds : ev_F_844abd2dea.Holds := Evidence.check_sound fault_F_844abd2dea_ok

/-- staleAgency in LEY-27337 Art. 34: Obsolete institution 'PROMUDEH' cited in live Art. 34 of LEY-27337. Renombrado MIMDES (2002) y luego MIMP (2012) -/
def ev_F_aad5b7c305 : Evidence := Evidence.staleAgency "ncia con la política nacional dictada por el " "PROMUDEH" "." "ncia con la política nacional dictada por el PROMUDEH." "Los planes, programas y acciones se desarrollarán teniendo en cuenta la situación social y cultural del niño y del adolescente, en concorda" "" "Los planes, programas y acciones se desarrollarán teniendo en cuenta la situación social y cultural del niño y del adolescente, en concordancia con la política nacional dictada por el PROMUDEH."
theorem fault_F_aad5b7c305_ok : ev_F_aad5b7c305.check = true := by decide +kernel
theorem fault_F_aad5b7c305_holds : ev_F_aad5b7c305.Holds := Evidence.check_sound fault_F_aad5b7c305_ok

/-- staleAgency in LEY-27337 Art. 58: Obsolete institution 'PROMUDEH' cited in live Art. 58 of LEY-27337. Renombrado MIMDES (2002) y luego MIMP (2012) -/
def ev_F_31cf992a68 : Evidence := Evidence.staleAgency "El " "PROMUDEH" ", en coordinación con el Sector Trabajo y con" "El PROMUDEH, en coordinación con el Sector Trabajo y con" "" "sulta con los gremios laborales y empresariales, establecerá periódicamente una relación de trabajos y actividades peligrosas o nocivas para la salud física o moral de los adolescentes en las que no deberá ocupárseles." "El PROMUDEH, en coordinación con el Sector Trabajo y consulta con los gremios laborales y empresariales, establecerá periódicamente una relación de trabajos y actividades peligrosas o nocivas para la salud física o moral de los adolescentes en las que no deberá ocupárseles."
theorem fault_F_31cf992a68_ok : ev_F_31cf992a68.check = true := by decide +kernel
theorem fault_F_31cf992a68_holds : ev_F_31cf992a68.Holds := Evidence.check_sound fault_F_31cf992a68_ok

/-- staleAgency in LEY-28611 Art. 33: Obsolete institution 'CONAM' cited in live Art. 33 of LEY-28611. Absorbido por el Ministerio del Ambiente - MINAM (D.L. N.° 1013, 2008) -/
def ev_F_d84c4c0a5d : Evidence := Evidence.staleAgency "D. CONSEJO DIRECTIVO N° 004-2007-" "CONAM" "-CD (Aprueban propuesta de Límites Máximos Pe" "D. CONSEJO DIRECTIVO N° 004-2007-CONAM-CD (Aprueban propuesta de Límites Máximos Pe" "" "rmisibles (LMP) de Emisiones Gaseosas y Partículas del Subsector Electricidad)" "D. CONSEJO DIRECTIVO N° 004-2007-CONAM-CD (Aprueban propuesta de Límites Máximos Permisibles (LMP) de Emisiones Gaseosas y Partículas del Subsector Electricidad)"
theorem fault_F_d84c4c0a5d_ok : ev_F_d84c4c0a5d.check = true := by decide +kernel
theorem fault_F_d84c4c0a5d_holds : ev_F_d84c4c0a5d.Holds := Evidence.check_sound fault_F_d84c4c0a5d_ok

/-- missingArt in DL-635 Art. 319: Cites Art. 313 of DL-635, which does not exist in DL-635 -/
def ev_F_ca0d579076 : Evidence := Evidence.missingArt law_DL_635 "313" "6.- Privativa de libertad no menor de veinte años, si como efecto de " "la comisión de los hechos contenidos en el artículo 313 se producen lesiones graves o muerte, siempre que el agente haya podido preveer" " estos resultados." "6.- Privativa de libertad no menor de veinte años, si como efecto de la comisión de los hechos contenidos en el artículo 313 se producen lesiones graves o muerte, siempre que el agente haya podido preveer estos resultados."
theorem fault_F_ca0d579076_ok : ev_F_ca0d579076.check = true := by decide +kernel
theorem fault_F_ca0d579076_holds : ev_F_ca0d579076.Holds := Evidence.check_sound fault_F_ca0d579076_ok

/-- missingArt in LEY-26702 Art. 351: Cites Art. 378 of DL-635, which does not exist in DL-635 -/
def ev_F_61718a2a87 : Evidence := Evidence.missingArt law_DL_635 "378" "Quien desatienda el requerimiento a que se refiere el párrafo anterior, queda incurso en el delito de abuso de " "autoridad previsto en el primer párrafo del artículo 378 del Código Penal.\nAdicionalmente, el Superintendente formulará la denuncia" " que corresponda, con el objeto de que se promueva acción penal contra los infractores, proceso en el cual la Superintendencia será considerada como agraviada. Le corresponde, por tanto, constituirse como parte civil y ofrecer las pruebas necesarias para esclarecer el delito." "Quien desatienda el requerimiento a que se refiere el párrafo anterior, queda incurso en el delito de abuso de autoridad previsto en el primer párrafo del artículo 378 del Código Penal.\nAdicionalmente, el Superintendente formulará la denuncia que corresponda, con el objeto de que se promueva acción penal contra los infractores, proceso en el cual la Superintendencia será considerada como agraviada. Le corresponde, por tanto, constituirse como parte civil y ofrecer las pruebas necesarias para esclarecer el delito."
theorem fault_F_61718a2a87_ok : ev_F_61718a2a87.check = true := by decide +kernel
theorem fault_F_61718a2a87_holds : ev_F_61718a2a87.Holds := Evidence.check_sound fault_F_61718a2a87_ok

/-- missingArt in LEY-32069 Art. 100: Cites Art. 252 of DS-006-2026-JUS, which does not exist in DS-006-2026-JUS -/
def ev_F_9d9d0b078b : Evidence := Evidence.missingArt law_DS_006_2026_JUS "252" "100.3. Las infracciones establecidas en el presente artículo prescriben, a los cuatro años de cometidas, " "en concordancia con lo establecido en el artículo 252 del Texto Único Ordenado de la Ley 27444, Ley del Procedimiento Administrativo" " General, aprobado mediante Decreto Supremo 004-2019-JUS." "100.3. Las infracciones establecidas en el presente artículo prescriben, a los cuatro años de cometidas, en concordancia con lo establecido en el artículo 252 del Texto Único Ordenado de la Ley 27444, Ley del Procedimiento Administrativo General, aprobado mediante Decreto Supremo 004-2019-JUS."
theorem fault_F_9d9d0b078b_ok : ev_F_9d9d0b078b.check = true := by decide +kernel
theorem fault_F_9d9d0b078b_holds : ev_F_9d9d0b078b.Holds := Evidence.check_sound fault_F_9d9d0b078b_ok

/-- repealedArt in LEY-26702 Art. 333: Cites Art. 332 of LEY-26702, which is repealed in SPIJ -/
def ev_F_00b09383d7 : Evidence := Evidence.repealedArt law_LEY_26702 338 "332" "Artículo " "333.- EXCEPCION A LOS PLAZOS INDICADOS EN EL ARTICULO 332.\nNo están incluidos en los plazos referidos en el artículo anterior, aquellos" " casos regulados por leyes específicas nacionales o convenios internacionales, los que así se estipule en la respectiva póliza tales como las indemnizaciones por siniestros ocasionados exclusivamente por robo o hurto de automóviles, aquellos donde se haya iniciado un proceso arbitral, y aquellos donde se haya iniciado un proceso judicial en que no sea parte la compañía de seguros." "Artículo 333.- EXCEPCION A LOS PLAZOS INDICADOS EN EL ARTICULO 332.\nNo están incluidos en los plazos referidos en el artículo anterior, aquellos casos regulados por leyes específicas nacionales o convenios internacionales, los que así se estipule en la respectiva póliza tales como las indemnizaciones por siniestros ocasionados exclusivamente por robo o hurto de automóviles, aquellos donde se haya iniciado un proceso arbitral, y aquellos donde se haya iniciado un proceso judicial en que no sea parte la compañía de seguros."
theorem fault_F_00b09383d7_ok : ev_F_00b09383d7.check = true := by decide +kernel
theorem fault_F_00b09383d7_holds : ev_F_00b09383d7.Holds := Evidence.check_sound fault_F_00b09383d7_ok

/-- repealedLaw in DS-115-2025-PCM Art. 3: In-force article cites TUO anterior de la Ley Nº 27444 (D.S. Nº 004-2019-JUS, derogado) (repealed by DS-006-2026-JUS) -/
def ev_F_8c8f33f534 : Evidence := Evidence.repealedLaw law_DS_004_2019_JUS "a) Las entidades de la Administración Pública establecidas en el artículo I del Título Preliminar del Texto Único Ordenado de la Ley Nº 27444, Ley del Procedimiento " "Administrativo General, aprobado mediante Decreto Supremo Nº 004-2019-JUS, o norma que lo sustituya." "" "a) Las entidades de la Administración Pública establecidas en el artículo I del Título Preliminar del Texto Único Ordenado de la Ley Nº 27444, Ley del Procedimiento Administrativo General, aprobado mediante Decreto Supremo Nº 004-2019-JUS, o norma que lo sustituya."
theorem fault_F_8c8f33f534_ok : ev_F_8c8f33f534.check = true := by decide +kernel
theorem fault_F_8c8f33f534_holds : ev_F_8c8f33f534.Holds := Evidence.check_sound fault_F_8c8f33f534_ok

/-- unbalancedDelims in LEY-27785 Art. 17: Unbalanced parentheses in Art. 17 of LEY-27785 -/
def ev_F_76249472fc : Evidence := Evidence.unbalancedDelims "R. N° 391-2008-CG(Aprueban Modelo de Categorización de Entidades para establecer niveles remunerativos de Jefes de los Órganos de Control Institucional de las Entidades bajo el"
theorem fault_F_76249472fc_ok : ev_F_76249472fc.check = true := by decide +kernel
theorem fault_F_76249472fc_holds : ev_F_76249472fc.Holds := Evidence.check_sound fault_F_76249472fc_ok

end PeLaw.Faults.F03
