import PeLaw.Kernel
import PeLaw.Data.D00
import PeLaw.Data.D01
import PeLaw.Data.D02
import PeLaw.Data.D03
import PeLaw.Data.D04
import PeLaw.Data.D05
import PeLaw.Data.D06

namespace PeLaw.Faults.F01
open PeLaw
open PeLaw.Data.D00
open PeLaw.Data.D01
open PeLaw.Data.D02
open PeLaw.Data.D03
open PeLaw.Data.D04
open PeLaw.Data.D05
open PeLaw.Data.D06

/-- duplicateArt in DL-635 Art. 170: Duplicate article designation '170' (3 occurrences) in DL-635 -/
def ev_F_82dc490dc2 : Evidence := Evidence.duplicateArt law_DL_635 "170"
theorem fault_F_82dc490dc2_ok : ev_F_82dc490dc2.check = true := by decide +kernel
theorem fault_F_82dc490dc2_holds : ev_F_82dc490dc2.Holds := Evidence.check_sound fault_F_82dc490dc2_ok

/-- duplicateArt in DL-635 Art. 215: Duplicate article designation '215' (2 occurrences) in DL-635 -/
def ev_F_399db7ea77 : Evidence := Evidence.duplicateArt law_DL_635 "215"
theorem fault_F_399db7ea77_ok : ev_F_399db7ea77.check = true := by decide +kernel
theorem fault_F_399db7ea77_holds : ev_F_399db7ea77.Holds := Evidence.check_sound fault_F_399db7ea77_ok

/-- duplicateArt in DL-635 Art. 234: Duplicate article designation '234' (3 occurrences) in DL-635 -/
def ev_F_3791a08637 : Evidence := Evidence.duplicateArt law_DL_635 "234"
theorem fault_F_3791a08637_ok : ev_F_3791a08637.check = true := by decide +kernel
theorem fault_F_3791a08637_holds : ev_F_3791a08637.Holds := Evidence.check_sound fault_F_3791a08637_ok

/-- duplicateArt in DL-635 Art. 312: Duplicate article designation '312' (3 occurrences) in DL-635 -/
def ev_F_6a12a359de : Evidence := Evidence.duplicateArt law_DL_635 "312"
theorem fault_F_6a12a359de_ok : ev_F_6a12a359de.check = true := by decide +kernel
theorem fault_F_6a12a359de_holds : ev_F_6a12a359de.Holds := Evidence.check_sound fault_F_6a12a359de_ok

/-- duplicateArt in DL-635 Art. 69: Duplicate article designation '69' (2 occurrences) in DL-635 -/
def ev_F_5a86d2c6d7 : Evidence := Evidence.duplicateArt law_DL_635 "69"
theorem fault_F_5a86d2c6d7_ok : ev_F_5a86d2c6d7.check = true := by decide +kernel
theorem fault_F_5a86d2c6d7_holds : ev_F_5a86d2c6d7.Holds := Evidence.check_sound fault_F_5a86d2c6d7_ok

/-- skippedArt in DL-635 Art. 262: Skipped article number 263 between Art. 262 and Art. 264 in DL-635 -/
def ev_F_5041d5e179 : Evidence := Evidence.skippedArt law_DL_635 309 310 "262" "264" "263"
theorem fault_F_5041d5e179_ok : ev_F_5041d5e179.check = true := by decide +kernel
theorem fault_F_5041d5e179_holds : ev_F_5041d5e179.Holds := Evidence.check_sound fault_F_5041d5e179_ok

/-- staleAgency in DL-1440 Art. 3: Obsolete institution 'Consejo Nacional de la Magistratura' cited in live Art. 3 of DL-1440. Reemplazado por la Junta Nacional de Justicia (Ley N.° 30904, 2019) -/
def ev_F_0399a926c8 : Evidence := Evidence.staleAgency "o Nacional de Identificación y Estado Civil, " "Consejo Nacional de la Magistratura" ", Defensoría del Pueblo, Tribunal Constitucio" "o Nacional de Identificación y Estado Civil, Consejo Nacional de la Magistratura, Defensoría del Pueblo, Tribunal Constitucio" "2. Ministerio Público, Jurado Nacional de Elecciones, Oficina Nacional de Procesos Electorales, Registr" "nal y Contraloría General de la República." "2. Ministerio Público, Jurado Nacional de Elecciones, Oficina Nacional de Procesos Electorales, Registro Nacional de Identificación y Estado Civil, Consejo Nacional de la Magistratura, Defensoría del Pueblo, Tribunal Constitucional y Contraloría General de la República."
theorem fault_F_0399a926c8_ok : ev_F_0399a926c8.check = true := by decide +kernel
theorem fault_F_0399a926c8_holds : ev_F_0399a926c8.Holds := Evidence.check_sound fault_F_0399a926c8_ok

/-- staleAgency in LEY-26487 Art. 8: Obsolete institution 'Consejo Nacional de la Magistratura' cited in live Art. 8 of LEY-26487. Reemplazado por la Junta Nacional de Justicia (Ley N.° 30904, 2019) -/
def ev_F_99fd4edb9b : Evidence := Evidence.staleAgency " de Procesos Electorales. Es nombrado por el " "Consejo Nacional de la Magistratura" " por un período renovable de cuatro (4) años " " de Procesos Electorales. Es nombrado por el Consejo Nacional de la Magistratura por un período renovable de cuatro (4) años " "Artículo 8.- El Jefe es la autoridad máxima de la Oficina Nacional" "y mediante concurso público. Está afecto a las mismas incompatibilidades previstas por los integrantes del Pleno del Jurado Nacional de Elecciones." "Artículo 8.- El Jefe es la autoridad máxima de la Oficina Nacional de Procesos Electorales. Es nombrado por el Consejo Nacional de la Magistratura por un período renovable de cuatro (4) años y mediante concurso público. Está afecto a las mismas incompatibilidades previstas por los integrantes del Pleno del Jurado Nacional de Elecciones."
theorem fault_F_99fd4edb9b_ok : ev_F_99fd4edb9b.check = true := by decide +kernel
theorem fault_F_99fd4edb9b_holds : ev_F_99fd4edb9b.Holds := Evidence.check_sound fault_F_99fd4edb9b_ok

/-- staleAgency in LEY-26702 Art. 54: Obsolete institution 'CONASEV' cited in live Art. 54 of LEY-26702. Renombrada Superintendencia del Mercado de Valores - SMV (Ley N.° 29782, 2011) -/
def ev_F_7fe1be2335 : Evidence := Evidence.staleAgency "El Presidente de la " "CONASEV" ", el Superintendente, los trabajadores de amb" "El Presidente de la CONASEV, el Superintendente, los trabajadores de amb" "" "as instituciones, así como sus cónyuges, no pueden ser titulares de acciones de empresa alguna en los sistemas financiero o de seguros." "El Presidente de la CONASEV, el Superintendente, los trabajadores de ambas instituciones, así como sus cónyuges, no pueden ser titulares de acciones de empresa alguna en los sistemas financiero o de seguros."
theorem fault_F_7fe1be2335_ok : ev_F_7fe1be2335.check = true := by decide +kernel
theorem fault_F_7fe1be2335_holds : ev_F_7fe1be2335.Holds := Evidence.check_sound fault_F_7fe1be2335_ok

/-- staleAgency in LEY-26887 Art. 262-I: Obsolete institution 'CONASEV' cited in live Art. 262-I of LEY-26887. Renombrada Superintendencia del Mercado de Valores - SMV (Ley N.° 29782, 2011) -/
def ev_F_023abef32b : Evidence := Evidence.staleAgency " como en el Portal del Mercado de Valores de " "CONASEV" "." " como en el Portal del Mercado de Valores de CONASEV." "Dicha difusión deberá ser efectuada anualmente y durante el segundo trimestre de cada año en la página web de la sociedad y del fiduciario, así" "" "Dicha difusión deberá ser efectuada anualmente y durante el segundo trimestre de cada año en la página web de la sociedad y del fiduciario, así como en el Portal del Mercado de Valores de CONASEV."
theorem fault_F_023abef32b_ok : ev_F_023abef32b.check = true := by decide +kernel
theorem fault_F_023abef32b_holds : ev_F_023abef32b.Holds := Evidence.check_sound fault_F_023abef32b_ok

/-- staleAgency in LEY-27287 Art. 279: Obsolete institution 'CONASEV' cited in live Art. 279 of LEY-27287. Renombrada Superintendencia del Mercado de Valores - SMV (Ley N.° 29782, 2011) -/
def ev_F_e2107811df : Evidence := Evidence.staleAgency "2. " "CONASEV" ": Comisión Nacional Supervisora de Empresas y" "2. CONASEV: Comisión Nacional Supervisora de Empresas y" "" " Valores." "2. CONASEV: Comisión Nacional Supervisora de Empresas y Valores."
theorem fault_F_e2107811df_ok : ev_F_e2107811df.check = true := by decide +kernel
theorem fault_F_e2107811df_holds : ev_F_e2107811df.Holds := Evidence.check_sound fault_F_e2107811df_ok

/-- staleAgency in LEY-27337 Art. 31: Obsolete institution 'PROMUDEH' cited in live Art. 31 of LEY-27337. Renombrado MIMDES (2002) y luego MIMP (2012) -/
def ev_F_9ac60404cc : Evidence := Evidence.staleAgency "ue desarrollan las instancias ejecutivas. El " "PROMUDEH" " coordinará con dichas entidades técnicas reg" "ue desarrollan las instancias ejecutivas. El PROMUDEH coordinará con dichas entidades técnicas reg" "Los gobiernos regionales y locales establecerán, dentro de sus respectivas jurisdicciones, entidades técnicas semejantes al Ente Rector del sistema, las que tendrán a su cargo la normatividad, los registros, la supervisión y la evaluación de las acciones q" "ionales y locales el cumplimiento de sus funciones." "Los gobiernos regionales y locales establecerán, dentro de sus respectivas jurisdicciones, entidades técnicas semejantes al Ente Rector del sistema, las que tendrán a su cargo la normatividad, los registros, la supervisión y la evaluación de las acciones que desarrollan las instancias ejecutivas. El PROMUDEH coordinará con dichas entidades técnicas regionales y locales el cumplimiento de sus funciones."
theorem fault_F_9ac60404cc_ok : ev_F_9ac60404cc.check = true := by decide +kernel
theorem fault_F_9ac60404cc_holds : ev_F_9ac60404cc.Holds := Evidence.check_sound fault_F_9ac60404cc_ok

/-- staleAgency in LEY-27337 Art. 39: Obsolete institution 'PROMUDEH' cited in live Art. 39 of LEY-27337. Renombrado MIMDES (2002) y luego MIMP (2012) -/
def ev_F_0465460c28 : Evidence := Evidence.staleAgency "s nacionales de asistencia especializada. El " "PROMUDEH" " convocará para la ejecución de estos program" "s nacionales de asistencia especializada. El PROMUDEH convocará para la ejecución de estos program" "El niño y el adolescente víctimas de la violencia armada y/o desplazados de su lugar de origen serán atendidos mediante programa" "as a organismos públicos y privados, tanto nacionales como internacionales, competentes en la materia." "El niño y el adolescente víctimas de la violencia armada y/o desplazados de su lugar de origen serán atendidos mediante programas nacionales de asistencia especializada. El PROMUDEH convocará para la ejecución de estos programas a organismos públicos y privados, tanto nacionales como internacionales, competentes en la materia."
theorem fault_F_0465460c28_ok : ev_F_0465460c28.check = true := by decide +kernel
theorem fault_F_0465460c28_holds : ev_F_0465460c28.Holds := Evidence.check_sound fault_F_0465460c28_ok

/-- staleAgency in LEY-28611 Art. 28: Obsolete institution 'CONAM' cited in live Art. 28 of LEY-28611. Absorbido por el Ministerio del Ambiente - MINAM (D.L. N.° 1013, 2008) -/
def ev_F_66b8dc3fe3 : Evidence := Evidence.staleAgency "nado por causas naturales o tecnológicas, el " "CONAM" ", en coordinación con el Instituto Nacional d" "nado por causas naturales o tecnológicas, el CONAM, en coordinación con el Instituto Nacional d" "En caso de ocurrencia de algún daño ambiental súbito y significativo ocasio" "e Defensa Civil y el Ministerio de Salud u otras entidades con competencia ambiental, debe declarar la Emergencia Ambiental y establecer planes especiales en el marco de esta Declaratoria. Por ley y su reglamento se regula el procedimiento y la declaratoria de dicha Emergencia." "En caso de ocurrencia de algún daño ambiental súbito y significativo ocasionado por causas naturales o tecnológicas, el CONAM, en coordinación con el Instituto Nacional de Defensa Civil y el Ministerio de Salud u otras entidades con competencia ambiental, debe declarar la Emergencia Ambiental y establecer planes especiales en el marco de esta Declaratoria. Por ley y su reglamento se regula el procedimiento y la declaratoria de dicha Emergencia."
theorem fault_F_66b8dc3fe3_ok : ev_F_66b8dc3fe3.check = true := by decide +kernel
theorem fault_F_66b8dc3fe3_holds : ev_F_66b8dc3fe3.Holds := Evidence.check_sound fault_F_66b8dc3fe3_ok

/-- missingArt in DL-635 Art. 203: Cites Art. 204 of DL-635, which does not exist in DL-635 -/
def ev_F_19023d87c4 : Evidence := Evidence.missingArt law_DL_635 "204" "" "Artículo 204, inc 4:\nDICE:\n4. Se trata de bienes del Estado o destinados a servicios públicos" " o de comunidades campesinas nativas." "Artículo 204, inc 4:\nDICE:\n4. Se trata de bienes del Estado o destinados a servicios públicos o de comunidades campesinas nativas."
theorem fault_F_19023d87c4_ok : ev_F_19023d87c4.check = true := by decide +kernel
theorem fault_F_19023d87c4_holds : ev_F_19023d87c4.Holds := Evidence.check_sound fault_F_19023d87c4_ok

/-- missingArt in DS-021-2019-JUS Art. 4: Cites Art. 377 of DL-635, which does not exist in DL-635 -/
def ev_F_ab69560dee : Evidence := Evidence.missingArt law_DL_635 "377" "Los funcionarios o servidores públicos que incumplieran con las disposiciones a que se refiere esta Ley serán sancionados por la comisión de una falta grave, pudiendo ser incluso denunciados penalmente por la comisión de delito de Abuso " "de Autoridad a que hace referencia el artículo 377 del Código Penal.\nEl cumplimiento de esta disposición no podrá dar lugar a" " represalias contra los funcionarios responsables de entregar la información solicitada." "Los funcionarios o servidores públicos que incumplieran con las disposiciones a que se refiere esta Ley serán sancionados por la comisión de una falta grave, pudiendo ser incluso denunciados penalmente por la comisión de delito de Abuso de Autoridad a que hace referencia el artículo 377 del Código Penal.\nEl cumplimiento de esta disposición no podrá dar lugar a represalias contra los funcionarios responsables de entregar la información solicitada."
theorem fault_F_ab69560dee_ok : ev_F_ab69560dee.check = true := by decide +kernel
theorem fault_F_ab69560dee_holds : ev_F_ab69560dee.Holds := Evidence.check_sound fault_F_ab69560dee_ok

/-- missingArt in LEY-27287 Art. 255: Cites Art. 285 of LEY-27287, which does not exist in LEY-27287 -/
def ev_F_0896fed234 : Evidence := Evidence.missingArt law_LEY_27287 "285" "representar derechos o índices referidos a otros valores mobiliarios e instrumentos financieros, o la combinación de los derechos antes señalados o los que la ley permita " "y/o los que las autoridades señaladas en el Artículo 285 determinen y autoricen.\n255.6 Los valores mobiliarios constituyen títulos ejecutivos" " conforme a la ley procesal, sin que se requiera de su protesto para el ejercicio de las acciones derivadas de ellos." "representar derechos o índices referidos a otros valores mobiliarios e instrumentos financieros, o la combinación de los derechos antes señalados o los que la ley permita y/o los que las autoridades señaladas en el Artículo 285 determinen y autoricen.\n255.6 Los valores mobiliarios constituyen títulos ejecutivos conforme a la ley procesal, sin que se requiera de su protesto para el ejercicio de las acciones derivadas de ellos."
theorem fault_F_0896fed234_ok : ev_F_0896fed234.check = true := by decide +kernel
theorem fault_F_0896fed234_holds : ev_F_0896fed234.Holds := Evidence.check_sound fault_F_0896fed234_ok

/-- repealedArt in DS-055-99-EF Art. 35: Relative 'el artículo anterior' points to Art. 34-A of DS-055-99-EF, which is repealed -/
def ev_F_c88be6a955 : Evidence := Evidence.repealedArt law_DS_055_99_EF 36 "34-A" "" "El saldo a favor establecido en el artículo anterior se deducirá del Impuesto Bruto, si" " lo hubiere, de cargo del mismo sujeto. De no ser posible esa deducción en el período por no existir operaciones gravadas o ser éstas insuficientes para absorber dicho saldo, el exportador podrá compensarlo automáticamente con la deuda tributaria por pagos a cuenta y de regularización del Impuesto a la Renta." "El saldo a favor establecido en el artículo anterior se deducirá del Impuesto Bruto, si lo hubiere, de cargo del mismo sujeto. De no ser posible esa deducción en el período por no existir operaciones gravadas o ser éstas insuficientes para absorber dicho saldo, el exportador podrá compensarlo automáticamente con la deuda tributaria por pagos a cuenta y de regularización del Impuesto a la Renta."
theorem fault_F_c88be6a955_ok : ev_F_c88be6a955.check = true := by decide +kernel
theorem fault_F_c88be6a955_holds : ev_F_c88be6a955.Holds := Evidence.check_sound fault_F_c88be6a955_ok

/-- repealedArt in RM-010-93-JUS Art. 491: Cites Art. 471 of RM-010-93-JUS, which is repealed in SPIJ -/
def ev_F_520f075c25 : Evidence := Evidence.repealedArt law_RM_010_93_JUS 482 "471" "9. Veinte días para la realización de la audiencia de " "pruebas, conforme al segundo párrafo del Artículo 471.\n10. Cinco días para la realización de las audiencias especial y complementaria," " de ser el caso." "9. Veinte días para la realización de la audiencia de pruebas, conforme al segundo párrafo del Artículo 471.\n10. Cinco días para la realización de las audiencias especial y complementaria, de ser el caso."
theorem fault_F_520f075c25_ok : ev_F_520f075c25.check = true := by decide +kernel
theorem fault_F_520f075c25_holds : ev_F_520f075c25.Holds := Evidence.check_sound fault_F_520f075c25_ok

/-- unbalancedDelims in DS-133-2013-EF Art. 33: Unbalanced parentheses in Art. 33 of DS-133-2013-EF -/
def ev_F_3cf4340947 : Evidence := Evidence.unbalancedDelims "(El segundo párrafo fue derogado por el Artículo 14 del Decreto Legislativo Nº 953, publicado el 5 de febrero de 2004."
theorem fault_F_3cf4340947_ok : ev_F_3cf4340947.check = true := by decide +kernel
theorem fault_F_3cf4340947_holds : ev_F_3cf4340947.Holds := Evidence.check_sound fault_F_3cf4340947_ok

end PeLaw.Faults.F01
