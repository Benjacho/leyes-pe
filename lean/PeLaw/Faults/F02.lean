import PeLaw.Kernel
import PeLaw.Data.D00
import PeLaw.Data.D01
import PeLaw.Data.D02
import PeLaw.Data.D04
import PeLaw.Data.D06
import PeLaw.Data.D07

namespace PeLaw.Faults.F02
open PeLaw
open PeLaw.Data.D00
open PeLaw.Data.D01
open PeLaw.Data.D02
open PeLaw.Data.D04
open PeLaw.Data.D06
open PeLaw.Data.D07

/-- duplicateArt in DL-635 Art. 173: Duplicate article designation '173' (3 occurrences) in DL-635 -/
def ev_F_18308d9dc3 : Evidence := Evidence.duplicateArt law_DL_635 "173"
theorem fault_F_18308d9dc3_ok : ev_F_18308d9dc3.check = true := by decide +kernel
theorem fault_F_18308d9dc3_holds : ev_F_18308d9dc3.Holds := Evidence.check_sound fault_F_18308d9dc3_ok

/-- duplicateArt in DL-635 Art. 216: Duplicate article designation '216' (2 occurrences) in DL-635 -/
def ev_F_985a948cea : Evidence := Evidence.duplicateArt law_DL_635 "216"
theorem fault_F_985a948cea_ok : ev_F_985a948cea.check = true := by decide +kernel
theorem fault_F_985a948cea_holds : ev_F_985a948cea.Holds := Evidence.check_sound fault_F_985a948cea_ok

/-- duplicateArt in DL-635 Art. 272: Duplicate article designation '272' (2 occurrences) in DL-635 -/
def ev_F_6374675a3b : Evidence := Evidence.duplicateArt law_DL_635 "272"
theorem fault_F_6374675a3b_ok : ev_F_6374675a3b.check = true := by decide +kernel
theorem fault_F_6374675a3b_holds : ev_F_6374675a3b.Holds := Evidence.check_sound fault_F_6374675a3b_ok

/-- duplicateArt in DL-635 Art. 317: Duplicate article designation '317' (2 occurrences) in DL-635 -/
def ev_F_b7ea2a214e : Evidence := Evidence.duplicateArt law_DL_635 "317"
theorem fault_F_b7ea2a214e_ok : ev_F_b7ea2a214e.check = true := by decide +kernel
theorem fault_F_b7ea2a214e_holds : ev_F_b7ea2a214e.Holds := Evidence.check_sound fault_F_b7ea2a214e_ok

/-- duplicateArt in DL-635 Art. 75: Duplicate article designation '75' (4 occurrences) in DL-635 -/
def ev_F_b3e7868ce6 : Evidence := Evidence.duplicateArt law_DL_635 "75"
theorem fault_F_b3e7868ce6_ok : ev_F_b3e7868ce6.check = true := by decide +kernel
theorem fault_F_b3e7868ce6_holds : ev_F_b3e7868ce6.Holds := Evidence.check_sound fault_F_b3e7868ce6_ok

/-- skippedArt in DL-635 Art. 264: Skipped article number 265 between Art. 264 and Art. 266 in DL-635 -/
def ev_F_853f0ecfbf : Evidence := Evidence.skippedArt law_DL_635 310 311 "264" "266" "265"
theorem fault_F_853f0ecfbf_ok : ev_F_853f0ecfbf.check = true := by decide +kernel
theorem fault_F_853f0ecfbf_holds : ev_F_853f0ecfbf.Holds := Evidence.check_sound fault_F_853f0ecfbf_ok

/-- staleAgency in DL-957 Art. 167: Obsolete institution 'Consejo Nacional de la Magistratura' cited in live Art. 167 of DL-957. Reemplazado por la Junta Nacional de Justicia (Ley N.° 30904, 2019) -/
def ev_F_ad40c3b2c5 : Evidence := Evidence.staleAgency "e la Nación, Fiscales Supremos, miembros del " "Consejo Nacional de la Magistratura" ", Jurado Nacional de Elecciones y del Consejo" "e la Nación, Fiscales Supremos, miembros del Consejo Nacional de la Magistratura, Jurado Nacional de Elecciones y del Consejo" "República, Presidente del Consejo de Ministros, Congresistas, Ministros de Estado, Magistrados del Tribunal Constitucional, Vocales de la Corte Suprema, Fiscal d" " Supremo de Justicia Militar, Comandantes Generales de los Institutos Armados, Director General de la Policía Nacional, Presidente del Banco Central de Reserva," "República, Presidente del Consejo de Ministros, Congresistas, Ministros de Estado, Magistrados del Tribunal Constitucional, Vocales de la Corte Suprema, Fiscal de la Nación, Fiscales Supremos, miembros del Consejo Nacional de la Magistratura, Jurado Nacional de Elecciones y del Consejo Supremo de Justicia Militar, Comandantes Generales de los Institutos Armados, Director General de la Policía Nacional, Presidente del Banco Central de Reserva,"
theorem fault_F_ad40c3b2c5_ok : ev_F_ad40c3b2c5.check = true := by decide +kernel
theorem fault_F_ad40c3b2c5_holds : ev_F_ad40c3b2c5.Holds := Evidence.check_sound fault_F_ad40c3b2c5_ok

/-- staleAgency in LEY-26497 Art. 10: Obsolete institution 'Consejo Nacional de la Magistratura' cited in live Art. 10 of LEY-26497. Reemplazado por la Junta Nacional de Justicia (Ley N.° 30904, 2019) -/
def ev_F_563506ea2c : Evidence := Evidence.staleAgency "es nombrado mediante concurso público por el " "Consejo Nacional de la Magistratura" ". Ejerce el cargo por un período renovable de" "es nombrado mediante concurso público por el Consejo Nacional de la Magistratura. Ejerce el cargo por un período renovable de" "Artículo 10.- El jefe del Registro Nacional de Identificación y Estado Civil " " cuatro (4) años, conforme al artículo 183 de la Constitución Política del Perú." "Artículo 10.- El jefe del Registro Nacional de Identificación y Estado Civil es nombrado mediante concurso público por el Consejo Nacional de la Magistratura. Ejerce el cargo por un período renovable de cuatro (4) años, conforme al artículo 183 de la Constitución Política del Perú."
theorem fault_F_563506ea2c_ok : ev_F_563506ea2c.check = true := by decide +kernel
theorem fault_F_563506ea2c_holds : ev_F_563506ea2c.Holds := Evidence.check_sound fault_F_563506ea2c_ok

/-- staleAgency in LEY-26859 Art. 107: Obsolete institution 'Consejo Nacional de la Magistratura' cited in live Art. 107 of LEY-26859. Reemplazado por la Junta Nacional de Justicia (Ley N.° 30904, 2019) -/
def ev_F_115ded1a40 : Evidence := Evidence.staleAgency "os miembros del Tribunal Constitucional, del " "Consejo Nacional de la Magistratura" ", del Poder Judicial, del Ministerio Público," "os miembros del Tribunal Constitucional, del Consejo Nacional de la Magistratura, del Poder Judicial, del Ministerio Público," "b. L" " de los organismos integrantes del Sistema Electoral y el Defensor del Pueblo, si no han dejado el cargo 6 (seis) meses antes de la elección;" "b. Los miembros del Tribunal Constitucional, del Consejo Nacional de la Magistratura, del Poder Judicial, del Ministerio Público, de los organismos integrantes del Sistema Electoral y el Defensor del Pueblo, si no han dejado el cargo 6 (seis) meses antes de la elección;"
theorem fault_F_115ded1a40_ok : ev_F_115ded1a40.check = true := by decide +kernel
theorem fault_F_115ded1a40_holds : ev_F_115ded1a40.Holds := Evidence.check_sound fault_F_115ded1a40_ok

/-- staleAgency in LEY-27287 Art. 245: Obsolete institution 'CONASEV' cited in live Art. 245 of LEY-27287. Renombrada Superintendencia del Mercado de Valores - SMV (Ley N.° 29782, 2011) -/
def ev_F_ee5b663ff2 : Evidence := Evidence.staleAgency "fiere, operará mediante anotación en cuenta. " "CONASEV" " queda facultada para expedir las disposicion" "fiere, operará mediante anotación en cuenta. CONASEV queda facultada para expedir las disposicion" "propietario del Título de Crédito Hipotecario Negociable en tales registros. Asimismo, la transferencia del referido título valor, conjuntamente con los derechos que con" "es complementarias aplicables a la representación del Título de Crédito Hipotecario Negociable mediante anotación en cuenta.”" "propietario del Título de Crédito Hipotecario Negociable en tales registros. Asimismo, la transferencia del referido título valor, conjuntamente con los derechos que confiere, operará mediante anotación en cuenta. CONASEV queda facultada para expedir las disposiciones complementarias aplicables a la representación del Título de Crédito Hipotecario Negociable mediante anotación en cuenta.”"
theorem fault_F_ee5b663ff2_ok : ev_F_ee5b663ff2.check = true := by decide +kernel
theorem fault_F_ee5b663ff2_holds : ev_F_ee5b663ff2.Holds := Evidence.check_sound fault_F_ee5b663ff2_ok

/-- staleAgency in LEY-27337 Art. 152: Obsolete institution 'PROMUDEH' cited in live Art. 152 of LEY-27337. Renombrado MIMDES (2002) y luego MIMP (2012) -/
def ev_F_fde6c80b9b : Evidence := Evidence.staleAgency "ivel nacional y coordina sus acciones con el " "PROMUDEH" " y con las instituciones debidamente autoriza" "ivel nacional y coordina sus acciones con el PROMUDEH y con las instituciones debidamente autoriza" "La Policía especializada está organizada a n" "das." "La Policía especializada está organizada a nivel nacional y coordina sus acciones con el PROMUDEH y con las instituciones debidamente autorizadas."
theorem fault_F_fde6c80b9b_ok : ev_F_fde6c80b9b.check = true := by decide +kernel
theorem fault_F_fde6c80b9b_holds : ev_F_fde6c80b9b.Holds := Evidence.check_sound fault_F_fde6c80b9b_ok

/-- staleAgency in LEY-27337 Art. 32: Obsolete institution 'PROMUDEH' cited in live Art. 32 of LEY-27337. Renombrado MIMDES (2002) y luego MIMP (2012) -/
def ev_F_6a110f3568 : Evidence := Evidence.staleAgency "ctrices de carácter público, dictadas por el " "PROMUDEH" ", cuyo objetivo superior es garantizar sus de" "ctrices de carácter público, dictadas por el PROMUDEH, cuyo objetivo superior es garantizar sus de" "La política de promoción, protección y atención al niño y al adolescente es el conjunto de orientaciones y dire" "rechos consagrados en la normatividad." "La política de promoción, protección y atención al niño y al adolescente es el conjunto de orientaciones y directrices de carácter público, dictadas por el PROMUDEH, cuyo objetivo superior es garantizar sus derechos consagrados en la normatividad."
theorem fault_F_6a110f3568_ok : ev_F_6a110f3568.check = true := by decide +kernel
theorem fault_F_6a110f3568_holds : ev_F_6a110f3568.Holds := Evidence.check_sound fault_F_6a110f3568_ok

/-- staleAgency in LEY-27337 Art. 49: Obsolete institution 'PROMUDEH' cited in live Art. 49 of LEY-27337. Renombrado MIMDES (2002) y luego MIMP (2012) -/
def ev_F_46cf660ca8 : Evidence := Evidence.staleAgency "ión al adolescente trabajador corresponde al " "PROMUDEH" " en forma coordinada y complementaria con los" "ión al adolescente trabajador corresponde al PROMUDEH en forma coordinada y complementaria con los" "La protecc" " Sectores Trabajo, Salud y Educación, así como con los Gobiernos Regionales y Municipales." "La protección al adolescente trabajador corresponde al PROMUDEH en forma coordinada y complementaria con los Sectores Trabajo, Salud y Educación, así como con los Gobiernos Regionales y Municipales."
theorem fault_F_46cf660ca8_ok : ev_F_46cf660ca8.check = true := by decide +kernel
theorem fault_F_46cf660ca8_holds : ev_F_46cf660ca8.Holds := Evidence.check_sound fault_F_46cf660ca8_ok

/-- staleAgency in LEY-28611 Art. 32: Obsolete institution 'CONAM' cited in live Art. 32 of LEY-28611. Absorbido por el Ministerio del Ambiente - MINAM (D.L. N.° 1013, 2008) -/
def ev_F_6e24c1542c : Evidence := Evidence.staleAgency "D. CONSEJO DIRECTIVO N° 003-2007-" "CONAM" "-CD (Aprueban propuesta de Decreto Supremo pa" "D. CONSEJO DIRECTIVO N° 003-2007-CONAM-CD (Aprueban propuesta de Decreto Supremo pa" "" "ra la Aprobación de los Estándares de Calidad Ambiental (ECA) para Agua y su Estrategia de Implementación)" "D. CONSEJO DIRECTIVO N° 003-2007-CONAM-CD (Aprueban propuesta de Decreto Supremo para la Aprobación de los Estándares de Calidad Ambiental (ECA) para Agua y su Estrategia de Implementación)"
theorem fault_F_6e24c1542c_ok : ev_F_6e24c1542c.check = true := by decide +kernel
theorem fault_F_6e24c1542c_holds : ev_F_6e24c1542c.Holds := Evidence.check_sound fault_F_6e24c1542c_ok

/-- missingArt in DL-635 Art. 319: Cites Art. 313 of DL-635, which does not exist in DL-635 -/
def ev_F_1ef3d87e9e : Evidence := Evidence.missingArt law_DL_635 "313" "6.- Privativa de libertad no menor de veinte años, si como efecto de " "la comisión de los hechos contenidos en el artículo 313 se producen lesiones graves o muerte, siempre que el agente haya podido prever" " estos resultados." "6.- Privativa de libertad no menor de veinte años, si como efecto de la comisión de los hechos contenidos en el artículo 313 se producen lesiones graves o muerte, siempre que el agente haya podido prever estos resultados."
theorem fault_F_1ef3d87e9e_ok : ev_F_1ef3d87e9e.check = true := by decide +kernel
theorem fault_F_1ef3d87e9e_holds : ev_F_1ef3d87e9e.Holds := Evidence.check_sound fault_F_1ef3d87e9e_ok

/-- missingArt in LEY-26702 Art. 179: Cites Art. 247 of DL-635, which does not exist in DL-635 -/
def ev_F_55bd3b6526 : Evidence := Evidence.missingArt law_DL_635 "247" "o más operaciones de crédito, directas o indirectas, incluido el arrendamiento financiero o la prórroga o refinanciación de tales operaciones, queda sujeto a la " "sanción establecida en el primer párrafo del artículo 247 del Código Penal.\nSin perjuicio de la sanción penal a que se alude en el párrafo" " anterior, la empresa está facultada, para resolver el respectivo contrato o dar por vencidos todos los plazos pactados, procediendo a exigir la ejecución de las" "o más operaciones de crédito, directas o indirectas, incluido el arrendamiento financiero o la prórroga o refinanciación de tales operaciones, queda sujeto a la sanción establecida en el primer párrafo del artículo 247 del Código Penal.\nSin perjuicio de la sanción penal a que se alude en el párrafo anterior, la empresa está facultada, para resolver el respectivo contrato o dar por vencidos todos los plazos pactados, procediendo a exigir la ejecución de las"
theorem fault_F_55bd3b6526_ok : ev_F_55bd3b6526.check = true := by decide +kernel
theorem fault_F_55bd3b6526_holds : ev_F_55bd3b6526.Holds := Evidence.check_sound fault_F_55bd3b6526_ok

/-- missingArt in LEY-28611 Art. 149: Cites Art. 402 of DL-635, which does not exist in DL-635 -/
def ev_F_2ed4d74a87 : Evidence := Evidence.missingArt law_DL_635 "402" "149.2 En las investigaciones penales por los delitos tipificados en el Título Décimo Tercero del Libro Segundo del Código Penal que sean desestimadas, el fiscal evaluará la configuración del delito " "de Denuncia Calumniosa, contemplado en el artículo 402 del Código Penal." "" "149.2 En las investigaciones penales por los delitos tipificados en el Título Décimo Tercero del Libro Segundo del Código Penal que sean desestimadas, el fiscal evaluará la configuración del delito de Denuncia Calumniosa, contemplado en el artículo 402 del Código Penal."
theorem fault_F_2ed4d74a87_ok : ev_F_2ed4d74a87.check = true := by decide +kernel
theorem fault_F_2ed4d74a87_holds : ev_F_2ed4d74a87.Holds := Evidence.check_sound fault_F_2ed4d74a87_ok

/-- repealedArt in LEY-26702 Art. 289: Cites Art. 290 of LEY-26702, which is repealed in SPIJ -/
def ev_F_12db36b962 : Evidence := Evidence.repealedArt law_LEY_26702 295 "290" "4. Las cooperativas pueden realizar las operaciones señaladas en los numerales 2, 3b), 4, 6, 11, 15, 23, 28, 29 y 39 del artículo 221 y en el numeral iii del inciso 14 del artículo 275 de la presente ley. Las demás operaciones señaladas en el artículo 221 también podrán ser realizadas por estas empresas " "cuando cumplan los requisitos contenidos en el artículo 290;\n5. Serán de aplicación a estas sociedades las normas contenidas en la presente" " ley; y se encuentran sujetas a la supervisión directa de la Superintendencia." "4. Las cooperativas pueden realizar las operaciones señaladas en los numerales 2, 3b), 4, 6, 11, 15, 23, 28, 29 y 39 del artículo 221 y en el numeral iii del inciso 14 del artículo 275 de la presente ley. Las demás operaciones señaladas en el artículo 221 también podrán ser realizadas por estas empresas cuando cumplan los requisitos contenidos en el artículo 290;\n5. Serán de aplicación a estas sociedades las normas contenidas en la presente ley; y se encuentran sujetas a la supervisión directa de la Superintendencia."
theorem fault_F_12db36b962_ok : ev_F_12db36b962.check = true := by decide +kernel
theorem fault_F_12db36b962_holds : ev_F_12db36b962.Holds := Evidence.check_sound fault_F_12db36b962_ok

/-- repealedLaw in DS-021-2019-JUS Art. 11: In-force article cites TUO anterior de la Ley Nº 27444 (D.S. Nº 004-2019-JUS, derogado) (repealed by DS-006-2026-JUS) -/
def ev_F_ba8b2f07e8 : Evidence := Evidence.repealedLaw law_DS_004_2019_JUS "e) En los casos señalados en los literales c) y d) del presente artículo, el solicitante en un plazo no mayor de quince (15) días calendario puede interponer el recurso de apelación ante el Tribunal, asimismo en caso se haya presentado ante la entidad que emitió el acto impugnado, ésta debe elevarlo al Tribunal conforme lo establecido en el Texto Único Ordenado de " "la Ley Nº 27444, aprobado mediante Decreto Supremo Nº 004-2019-JUS. El Tribunal de Transparencia y Acceso" " a la Información Pública resuelve dicho recurso en el plazo máximo de diez (10) días hábiles, bajo responsabilidad." "e) En los casos señalados en los literales c) y d) del presente artículo, el solicitante en un plazo no mayor de quince (15) días calendario puede interponer el recurso de apelación ante el Tribunal, asimismo en caso se haya presentado ante la entidad que emitió el acto impugnado, ésta debe elevarlo al Tribunal conforme lo establecido en el Texto Único Ordenado de la Ley Nº 27444, aprobado mediante Decreto Supremo Nº 004-2019-JUS. El Tribunal de Transparencia y Acceso a la Información Pública resuelve dicho recurso en el plazo máximo de diez (10) días hábiles, bajo responsabilidad."
theorem fault_F_ba8b2f07e8_ok : ev_F_ba8b2f07e8.check = true := by decide +kernel
theorem fault_F_ba8b2f07e8_holds : ev_F_ba8b2f07e8.Holds := Evidence.check_sound fault_F_ba8b2f07e8_ok

/-- unbalancedDelims in LEY-26821 Art. 13: Unbalanced parentheses in Art. 13 of LEY-26821 -/
def ev_F_eb700fe167 : Evidence := Evidence.unbalancedDelims "declaración de caducidad del derecho de aprovechamiento en contratos de concesión forestal con fines maderables)"
theorem fault_F_eb700fe167_ok : ev_F_eb700fe167.check = true := by decide +kernel
theorem fault_F_eb700fe167_holds : ev_F_eb700fe167.Holds := Evidence.check_sound fault_F_eb700fe167_ok

end PeLaw.Faults.F02
