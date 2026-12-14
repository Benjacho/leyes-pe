import PeLaw.Kernel
import PeLaw.Data.D00
import PeLaw.Data.D02
import PeLaw.Data.D04
import PeLaw.Data.D06
import PeLaw.Data.D07

namespace PeLaw.Faults.F04
open PeLaw
open PeLaw.Data.D00
open PeLaw.Data.D02
open PeLaw.Data.D04
open PeLaw.Data.D06
open PeLaw.Data.D07

/-- duplicateArt in DL-635 Art. 199: Duplicate article designation '199' (3 occurrences) in DL-635 -/
def ev_F_6b907ccb3d : Evidence := Evidence.duplicateArt law_DL_635 "199"
theorem fault_F_6b907ccb3d_ok : ev_F_6b907ccb3d.check = true := by decide +kernel
theorem fault_F_6b907ccb3d_holds : ev_F_6b907ccb3d.Holds := Evidence.check_sound fault_F_6b907ccb3d_ok

/-- duplicateArt in DL-635 Art. 223: Duplicate article designation '223' (2 occurrences) in DL-635 -/
def ev_F_258c213f4f : Evidence := Evidence.duplicateArt law_DL_635 "223"
theorem fault_F_258c213f4f_ok : ev_F_258c213f4f.check = true := by decide +kernel
theorem fault_F_258c213f4f_holds : ev_F_258c213f4f.Holds := Evidence.check_sound fault_F_258c213f4f_ok

/-- duplicateArt in DL-635 Art. 296-A: Duplicate article designation '296-A' (2 occurrences) in DL-635 -/
def ev_F_f8370dcf3e : Evidence := Evidence.duplicateArt law_DL_635 "296-A"
theorem fault_F_f8370dcf3e_ok : ev_F_f8370dcf3e.check = true := by decide +kernel
theorem fault_F_f8370dcf3e_holds : ev_F_f8370dcf3e.Holds := Evidence.check_sound fault_F_f8370dcf3e_ok

/-- duplicateArt in DL-635 Art. 320: Duplicate article designation '320' (2 occurrences) in DL-635 -/
def ev_F_62be2f68d6 : Evidence := Evidence.duplicateArt law_DL_635 "320"
theorem fault_F_62be2f68d6_ok : ev_F_62be2f68d6.check = true := by decide +kernel
theorem fault_F_62be2f68d6_holds : ev_F_62be2f68d6.Holds := Evidence.check_sound fault_F_62be2f68d6_ok

/-- duplicateArt in OR-MOQUEGUA-H1458164 Art. 2: Duplicate article designation '2' (2 occurrences) in OR-MOQUEGUA-H1458164 -/
def ev_F_2751e7ade1 : Evidence := Evidence.duplicateArt law_OR_MOQUEGUA_H1458164 "2"
theorem fault_F_2751e7ade1_ok : ev_F_2751e7ade1.check = true := by decide +kernel
theorem fault_F_2751e7ade1_holds : ev_F_2751e7ade1.Holds := Evidence.check_sound fault_F_2751e7ade1_ok

/-- skippedArt in DS-156-2004-EF Art. 79: Skipped article number 80 between Art. 79 and Art. 81 in DS-156-2004-EF -/
def ev_F_ba3e613ffa : Evidence := Evidence.skippedArt law_DS_156_2004_EF 83 84 "79" "81" "80"
theorem fault_F_ba3e613ffa_ok : ev_F_ba3e613ffa.check = true := by decide +kernel
theorem fault_F_ba3e613ffa_holds : ev_F_ba3e613ffa.Holds := Evidence.check_sound fault_F_ba3e613ffa_ok

/-- staleAgency in DS-021-2019-JUS Art. 29: Obsolete institution 'Organismo Supervisor de las Contrataciones del Estado' cited in live Art. 29 of DS-021-2019-JUS. Reemplazado por el OECE bajo la Ley N.° 32069 (vigente desde 2025) -/
def ev_F_6dd7a0cb61 : Evidence := Evidence.staleAgency "tículo 29.- Información que debe publicar el " "Organismo Supervisor de las Contrataciones del Estado" " (OSCE)" "tículo 29.- Información que debe publicar el Organismo Supervisor de las Contrataciones del Estado (OSCE)" "Ar" "" "Artículo 29.- Información que debe publicar el Organismo Supervisor de las Contrataciones del Estado (OSCE)"
theorem fault_F_6dd7a0cb61_ok : ev_F_6dd7a0cb61.check = true := by decide +kernel
theorem fault_F_6dd7a0cb61_holds : ev_F_6dd7a0cb61.Holds := Evidence.check_sound fault_F_6dd7a0cb61_ok

/-- staleAgency in LEY-26497 Art. 14: Obsolete institution 'Consejo Nacional de la Magistratura' cited in live Art. 14 of LEY-26497. Reemplazado por la Junta Nacional de Justicia (Ley N.° 30904, 2019) -/
def ev_F_ffde178de2 : Evidence := Evidence.staleAgency "Artículo 14.- Corresponde al " "Consejo Nacional de la Magistratura" " declarar la vacancia del cargo de Jefe del R" "Artículo 14.- Corresponde al Consejo Nacional de la Magistratura declarar la vacancia del cargo de Jefe del R" "" "egistro Nacional de Identificación y Estado Civil. En los casos previstos en los incisos a) y b), del artículo anterior, declarará la vacancia dentro de los cinco (5) días de producidos. En los casos restantes, la declaración de vacancia se hará dentro del término de treinta (30) días." "Artículo 14.- Corresponde al Consejo Nacional de la Magistratura declarar la vacancia del cargo de Jefe del Registro Nacional de Identificación y Estado Civil. En los casos previstos en los incisos a) y b), del artículo anterior, declarará la vacancia dentro de los cinco (5) días de producidos. En los casos restantes, la declaración de vacancia se hará dentro del término de treinta (30) días."
theorem fault_F_ffde178de2_ok : ev_F_ffde178de2.check = true := by decide +kernel
theorem fault_F_ffde178de2_holds : ev_F_ffde178de2.Holds := Evidence.check_sound fault_F_ffde178de2_ok

/-- staleAgency in LEY-26887 Art. 253: Obsolete institution 'CONASEV' cited in live Art. 253 of LEY-26887. Renombrada Superintendencia del Mercado de Valores - SMV (Ley N.° 29782, 2011) -/
def ev_F_b1d14398fa : Evidence := Evidence.staleAgency "Artículo 253.- Control de " "CONASEV" "" "Artículo 253.- Control de CONASEV" "" "" "Artículo 253.- Control de CONASEV"
theorem fault_F_b1d14398fa_ok : ev_F_b1d14398fa.check = true := by decide +kernel
theorem fault_F_b1d14398fa_holds : ev_F_b1d14398fa.Holds := Evidence.check_sound fault_F_b1d14398fa_ok

/-- staleAgency in LEY-27287 Art. 264: Obsolete institution 'CONASEV' cited in live Art. 264 of LEY-27287. Renombrada Superintendencia del Mercado de Valores - SMV (Ley N.° 29782, 2011) -/
def ev_F_1c794c0b53 : Evidence := Evidence.staleAgency "264.3 La " "CONASEV" " podrá inscribir la emisión de Obligaciones d" "264.3 La CONASEV podrá inscribir la emisión de Obligaciones d" "" "istintas a Bonos y Papeles Comerciales, quedando autorizada para ello y para fijar sus condiciones y formalidades que deben ser observadas en su emisión, negociación, redención y rescate; así como para exceptuarlas de dichas condiciones." "264.3 La CONASEV podrá inscribir la emisión de Obligaciones distintas a Bonos y Papeles Comerciales, quedando autorizada para ello y para fijar sus condiciones y formalidades que deben ser observadas en su emisión, negociación, redención y rescate; así como para exceptuarlas de dichas condiciones."
theorem fault_F_1c794c0b53_ok : ev_F_1c794c0b53.check = true := by decide +kernel
theorem fault_F_1c794c0b53_holds : ev_F_1c794c0b53.Holds := Evidence.check_sound fault_F_1c794c0b53_ok

/-- staleAgency in LEY-27337 Art. 26: Obsolete institution 'PROMUDEH' cited in live Art. 26 of LEY-27337. Renombrado MIMDES (2002) y luego MIMP (2012) -/
def ev_F_aa2d66b4c6 : Evidence := Evidence.staleAgency "omoción de la Mujer y del Desarrollo Humano (" "PROMUDEH" ") promoverá, en los medios de comunicación ma" "omoción de la Mujer y del Desarrollo Humano (PROMUDEH) promoverá, en los medios de comunicación ma" "El Ministerio de Pr" "sivos, espacios destinados a la difusión de los derechos del niño y el adolescente. Para estos fines, podrá suscribir convenios de cooperación." "El Ministerio de Promoción de la Mujer y del Desarrollo Humano (PROMUDEH) promoverá, en los medios de comunicación masivos, espacios destinados a la difusión de los derechos del niño y el adolescente. Para estos fines, podrá suscribir convenios de cooperación."
theorem fault_F_aa2d66b4c6_ok : ev_F_aa2d66b4c6.check = true := by decide +kernel
theorem fault_F_aa2d66b4c6_holds : ev_F_aa2d66b4c6.Holds := Evidence.check_sound fault_F_aa2d66b4c6_ok

/-- staleAgency in LEY-27337 Art. 35: Obsolete institution 'PROMUDEH' cited in live Art. 35 of LEY-27337. Renombrado MIMDES (2002) y luego MIMP (2012) -/
def ev_F_4a05b85b46 : Evidence := Evidence.staleAgency "El " "PROMUDEH" " desarrollará programas especiales para los n" "El PROMUDEH desarrollará programas especiales para los n" "" "iños y adolescentes que presenten características peculiares propias de su persona o derivadas de una circunstancia social." "El PROMUDEH desarrollará programas especiales para los niños y adolescentes que presenten características peculiares propias de su persona o derivadas de una circunstancia social."
theorem fault_F_4a05b85b46_ok : ev_F_4a05b85b46.check = true := by decide +kernel
theorem fault_F_4a05b85b46_holds : ev_F_4a05b85b46.Holds := Evidence.check_sound fault_F_4a05b85b46_ok

/-- staleAgency in LEY-27337 Art. 70: Obsolete institution 'PROMUDEH' cited in live Art. 70 of LEY-27337. Renombrado MIMDES (2002) y luego MIMP (2012) -/
def ev_F_b8c528ea22 : Evidence := Evidence.staleAgency "Es competencia y responsabilidad del " "PROMUDEH" ", de la Defensoría del Niño y Adolescente y d" "Es competencia y responsabilidad del PROMUDEH, de la Defensoría del Niño y Adolescente y d" "" "e los Gobiernos Locales, vigilar el cumplimiento y aplicar las sanciones administrativas de su competencia cuando se encuentren amenazados o vulnerados los derechos de los niños y adolescentes." "Es competencia y responsabilidad del PROMUDEH, de la Defensoría del Niño y Adolescente y de los Gobiernos Locales, vigilar el cumplimiento y aplicar las sanciones administrativas de su competencia cuando se encuentren amenazados o vulnerados los derechos de los niños y adolescentes."
theorem fault_F_b8c528ea22_ok : ev_F_b8c528ea22.check = true := by decide +kernel
theorem fault_F_b8c528ea22_holds : ev_F_b8c528ea22.Holds := Evidence.check_sound fault_F_b8c528ea22_ok

/-- staleAgency in LEY-28611 Art. 56: Obsolete institution 'CONAM' cited in live Art. 56 of LEY-28611. Absorbido por el Ministerio del Ambiente - MINAM (D.L. N.° 1013, 2008) -/
def ev_F_f641603fae : Evidence := Evidence.staleAgency "El Consejo Nacional del Ambiente - " "CONAM" " es la Autoridad Ambiental Nacional y ente re" "El Consejo Nacional del Ambiente - CONAM es la Autoridad Ambiental Nacional y ente re" "" "ctor del Sistema Nacional de Gestión Ambiental. Sus funciones y atribuciones específicas se establecen por ley y se desarrollan en su Reglamento de Organización y Funciones." "El Consejo Nacional del Ambiente - CONAM es la Autoridad Ambiental Nacional y ente rector del Sistema Nacional de Gestión Ambiental. Sus funciones y atribuciones específicas se establecen por ley y se desarrollan en su Reglamento de Organización y Funciones."
theorem fault_F_f641603fae_ok : ev_F_f641603fae.check = true := by decide +kernel
theorem fault_F_f641603fae_holds : ev_F_f641603fae.Holds := Evidence.check_sound fault_F_f641603fae_ok

/-- missingArt in DL-635 Art. 57: Cites Art. 389 of DL-635, which does not exist in DL-635 -/
def ev_F_30002ad48f : Evidence := Evidence.missingArt law_DL_635 "389" "suspensión de la ejecución de la pena es inaplicable a los funcionarios o servidores públicos condenados por cualquiera de los delitos dolosos previstos en los " "artículos 384, 387, segundo párrafo del artículo 389, 395, 396, 399 y 401 del Código, así como para las personas condenadas por" " los delitos de agresiones en contra de las mujeres o integrantes del grupo familiar (artículo 122-B), por el delito de lesiones leves previstas en los literales" "suspensión de la ejecución de la pena es inaplicable a los funcionarios o servidores públicos condenados por cualquiera de los delitos dolosos previstos en los artículos 384, 387, segundo párrafo del artículo 389, 395, 396, 399 y 401 del Código, así como para las personas condenadas por los delitos de agresiones en contra de las mujeres o integrantes del grupo familiar (artículo 122-B), por el delito de lesiones leves previstas en los literales"
theorem fault_F_30002ad48f_ok : ev_F_30002ad48f.check = true := by decide +kernel
theorem fault_F_30002ad48f_holds : ev_F_30002ad48f.Holds := Evidence.check_sound fault_F_30002ad48f_ok

/-- missingArt in LEY-26702 Art. 358: Cites Art. 214 of DL-635, which does not exist in DL-635 -/
def ev_F_d4d36fd4b7 : Evidence := Evidence.missingArt law_DL_635 "214" "Orgánica de la Superintendencia de Banca y Seguros; y cobren a los usuarios tasas de interés activas superiores a las tasas máximas fijadas por el Banco Central " "de Reserva del Perú, en aplicación del artículo 214 del Código Penal, aprobado por Decreto Legislativo 635” ." "" "Orgánica de la Superintendencia de Banca y Seguros; y cobren a los usuarios tasas de interés activas superiores a las tasas máximas fijadas por el Banco Central de Reserva del Perú, en aplicación del artículo 214 del Código Penal, aprobado por Decreto Legislativo 635” ."
theorem fault_F_d4d36fd4b7_ok : ev_F_d4d36fd4b7.check = true := by decide +kernel
theorem fault_F_d4d36fd4b7_holds : ev_F_d4d36fd4b7.Holds := Evidence.check_sound fault_F_d4d36fd4b7_ok

/-- missingArt in LEY-32069 Art. 93: Cites Art. 252 of DS-006-2026-JUS, which does not exist in DS-006-2026-JUS -/
def ev_F_0af0932979 : Evidence := Evidence.missingArt law_DS_006_2026_JUS "252" "93.1. Las infracciones establecidas en la presente ley prescriben, para efectos de las sanciones, a los cuatro años de cometida de acuerdo con la clasificación de tipos infractores, " "en concordancia con lo establecido en el artículo 252 del Texto Único Ordenado de la Ley 27444, Ley del Procedimiento Administrativo" " General, aprobado mediante Decreto Supremo 004-2019-JUS." "93.1. Las infracciones establecidas en la presente ley prescriben, para efectos de las sanciones, a los cuatro años de cometida de acuerdo con la clasificación de tipos infractores, en concordancia con lo establecido en el artículo 252 del Texto Único Ordenado de la Ley 27444, Ley del Procedimiento Administrativo General, aprobado mediante Decreto Supremo 004-2019-JUS."
theorem fault_F_0af0932979_ok : ev_F_0af0932979.check = true := by decide +kernel
theorem fault_F_0af0932979_holds : ev_F_0af0932979.Holds := Evidence.check_sound fault_F_0af0932979_ok

/-- repealedArt in LEY-26702 Art. 333: Relative 'el artículo anterior' points to Art. 332 of LEY-26702, which is repealed -/
def ev_F_852e543c3f : Evidence := Evidence.repealedArt law_LEY_26702 338 "332" "No están " "incluidos en los plazos referidos en el artículo anterior, aquellos casos regulados por leyes" " específicas nacionales o convenios internacionales, los que así se estipule en la respectiva póliza tales como las indemnizaciones por siniestros ocasionados exclusivamente por robo o hurto de automóviles, aquellos donde se haya iniciado un proceso arbitral, y aquellos donde se haya iniciado un proceso judicial en que no sea parte la compañía de seguros." "No están incluidos en los plazos referidos en el artículo anterior, aquellos casos regulados por leyes específicas nacionales o convenios internacionales, los que así se estipule en la respectiva póliza tales como las indemnizaciones por siniestros ocasionados exclusivamente por robo o hurto de automóviles, aquellos donde se haya iniciado un proceso arbitral, y aquellos donde se haya iniciado un proceso judicial en que no sea parte la compañía de seguros."
theorem fault_F_852e543c3f_ok : ev_F_852e543c3f.check = true := by decide +kernel
theorem fault_F_852e543c3f_holds : ev_F_852e543c3f.Holds := Evidence.check_sound fault_F_852e543c3f_ok

/-- repealedLaw in LEY-32069 Art. 100: In-force article cites TUO anterior de la Ley Nº 27444 (D.S. Nº 004-2019-JUS, derogado) (repealed by DS-006-2026-JUS) -/
def ev_F_59c3d0fe93 : Evidence := Evidence.repealedLaw law_DS_004_2019_JUS "100.3. Las infracciones establecidas en el presente artículo prescriben, a los cuatro años de cometidas, en concordancia con lo establecido en el artículo 252 del Texto Único Ordenado de la Ley 27444, Ley del Procedimiento " "Administrativo General, aprobado mediante Decreto Supremo 004-2019-JUS." "" "100.3. Las infracciones establecidas en el presente artículo prescriben, a los cuatro años de cometidas, en concordancia con lo establecido en el artículo 252 del Texto Único Ordenado de la Ley 27444, Ley del Procedimiento Administrativo General, aprobado mediante Decreto Supremo 004-2019-JUS."
theorem fault_F_59c3d0fe93_ok : ev_F_59c3d0fe93.check = true := by decide +kernel
theorem fault_F_59c3d0fe93_holds : ev_F_59c3d0fe93.Holds := Evidence.check_sound fault_F_59c3d0fe93_ok

/-- unbalancedDelims in LEY-27785 Art. 22: Unbalanced parentheses in Art. 22 of LEY-27785 -/
def ev_F_8ece756d20 : Evidence := Evidence.unbalancedDelims "COMUNICADO N° 010-2006-CG (Aplicación de la Directiva Nº 012-2000-CG/OATJ-PRO “Autorización previa a la ejecución y pago de"
theorem fault_F_8ece756d20_ok : ev_F_8ece756d20.check = true := by decide +kernel
theorem fault_F_8ece756d20_holds : ev_F_8ece756d20.Holds := Evidence.check_sound fault_F_8ece756d20_ok

end PeLaw.Faults.F04
