import PeLaw.Kernel
import PeLaw.Data.D00
import PeLaw.Data.D01
import PeLaw.Data.D02
import PeLaw.Data.D03
import PeLaw.Data.D04
import PeLaw.Data.D05
import PeLaw.Data.D06
import PeLaw.Data.D07

namespace PeLaw.Faults.F05
open PeLaw
open PeLaw.Data.D00
open PeLaw.Data.D01
open PeLaw.Data.D02
open PeLaw.Data.D03
open PeLaw.Data.D04
open PeLaw.Data.D05
open PeLaw.Data.D06
open PeLaw.Data.D07

/-- duplicateArt in DL-635 Art. 2: Duplicate article designation '2' (3 occurrences) in DL-635 -/
def ev_F_2746fc0c64 : Evidence := Evidence.duplicateArt law_DL_635 "2"
theorem fault_F_2746fc0c64_ok : ev_F_2746fc0c64.check = true := by decide +kernel
theorem fault_F_2746fc0c64_holds : ev_F_2746fc0c64.Holds := Evidence.check_sound fault_F_2746fc0c64_ok

/-- duplicateArt in DL-635 Art. 224: Duplicate article designation '224' (2 occurrences) in DL-635 -/
def ev_F_1f9ee7bdb4 : Evidence := Evidence.duplicateArt law_DL_635 "224"
theorem fault_F_1f9ee7bdb4_ok : ev_F_1f9ee7bdb4.check = true := by decide +kernel
theorem fault_F_1f9ee7bdb4_holds : ev_F_1f9ee7bdb4.Holds := Evidence.check_sound fault_F_1f9ee7bdb4_ok

/-- duplicateArt in DL-635 Art. 296-B: Duplicate article designation '296-B' (2 occurrences) in DL-635 -/
def ev_F_05c1ea3d75 : Evidence := Evidence.duplicateArt law_DL_635 "296-B"
theorem fault_F_05c1ea3d75_ok : ev_F_05c1ea3d75.check = true := by decide +kernel
theorem fault_F_05c1ea3d75_holds : ev_F_05c1ea3d75.Holds := Evidence.check_sound fault_F_05c1ea3d75_ok

/-- duplicateArt in DL-635 Art. 323: Duplicate article designation '323' (3 occurrences) in DL-635 -/
def ev_F_2413eb977e : Evidence := Evidence.duplicateArt law_DL_635 "323"
theorem fault_F_2413eb977e_ok : ev_F_2413eb977e.check = true := by decide +kernel
theorem fault_F_2413eb977e_holds : ev_F_2413eb977e.Holds := Evidence.check_sound fault_F_2413eb977e_ok

/-- duplicateArt in OR-PIURA-H1459436 Art. 2: Duplicate article designation '2' (2 occurrences) in OR-PIURA-H1459436 -/
def ev_F_b044b05531 : Evidence := Evidence.duplicateArt law_OR_PIURA_H1459436 "2"
theorem fault_F_b044b05531_ok : ev_F_b044b05531.check = true := by decide +kernel
theorem fault_F_b044b05531_holds : ev_F_b044b05531.Holds := Evidence.check_sound fault_F_b044b05531_ok

/-- skippedArt in OR-PIURA-H1459435 Art. 6: Skipped article number 7 between Art. 6 and Art. 8 in OR-PIURA-H1459435 -/
def ev_F_00eba19cb8 : Evidence := Evidence.skippedArt law_OR_PIURA_H1459435 6 7 "6" "8" "7"
theorem fault_F_00eba19cb8_ok : ev_F_00eba19cb8.check = true := by decide +kernel
theorem fault_F_00eba19cb8_holds : ev_F_00eba19cb8.Holds := Evidence.check_sound fault_F_00eba19cb8_ok

/-- staleAgency in LEY-26487 Art. 14: Obsolete institution 'Consejo Nacional de la Magistratura' cited in live Art. 14 of LEY-26487. Reemplazado por la Junta Nacional de Justicia (Ley N.° 30904, 2019) -/
def ev_F_2c95a9a7ed : Evidence := Evidence.staleAgency "e) Destitución por el " "Consejo Nacional de la Magistratura" "." "e) Destitución por el Consejo Nacional de la Magistratura." "" "" "e) Destitución por el Consejo Nacional de la Magistratura."
theorem fault_F_2c95a9a7ed_ok : ev_F_2c95a9a7ed.check = true := by decide +kernel
theorem fault_F_2c95a9a7ed_holds : ev_F_2c95a9a7ed.Holds := Evidence.check_sound fault_F_2c95a9a7ed_ok

/-- staleAgency in LEY-26520 Art. 21: Obsolete institution 'Consejo Nacional de la Magistratura' cited in live Art. 21 of LEY-26520. Reemplazado por la Junta Nacional de Justicia (Ley N.° 30904, 2019) -/
def ev_F_1c1efc4aec : Evidence := Evidence.staleAgency "os del Tribunal Constitucional, miembros del " "Consejo Nacional de la Magistratura" ", Vocales de la Corte Suprema, Fiscales Supre" "os del Tribunal Constitucional, miembros del Consejo Nacional de la Magistratura, Vocales de la Corte Suprema, Fiscales Supre" "Dicha apertura no rige para la Presidencia de la República, representantes al Congreso, Ministros de Estado, miembr" "mos, Contralor General, miembros del Jurado Nacional de Elecciones, Jefe de la Oficina de Procesos Electorales y Jefe de la Oficina de Identificación y Registro Civil." "Dicha apertura no rige para la Presidencia de la República, representantes al Congreso, Ministros de Estado, miembros del Tribunal Constitucional, miembros del Consejo Nacional de la Magistratura, Vocales de la Corte Suprema, Fiscales Supremos, Contralor General, miembros del Jurado Nacional de Elecciones, Jefe de la Oficina de Procesos Electorales y Jefe de la Oficina de Identificación y Registro Civil."
theorem fault_F_1c1efc4aec_ok : ev_F_1c1efc4aec.check = true := by decide +kernel
theorem fault_F_1c1efc4aec_holds : ev_F_1c1efc4aec.Holds := Evidence.check_sound fault_F_1c1efc4aec_ok

/-- staleAgency in LEY-26887 Art. 262-A: Obsolete institution 'CONASEV' cited in live Art. 262-A of LEY-26887. Renombrada Superintendencia del Mercado de Valores - SMV (Ley N.° 29782, 2011) -/
def ev_F_1c38dd5d21 : Evidence := Evidence.staleAgency "era y en el Portal del Mercado de Valores de " "CONASEV" ". Adicionalmente, podrán utilizarse otros med" "era y en el Portal del Mercado de Valores de CONASEV. Adicionalmente, podrán utilizarse otros med" "Dicha difusión deberá ser efectuada en la página web de la sociedad si la tuvi" "ios de difusión masiva." "Dicha difusión deberá ser efectuada en la página web de la sociedad si la tuviera y en el Portal del Mercado de Valores de CONASEV. Adicionalmente, podrán utilizarse otros medios de difusión masiva."
theorem fault_F_1c38dd5d21_ok : ev_F_1c38dd5d21.check = true := by decide +kernel
theorem fault_F_1c38dd5d21_holds : ev_F_1c38dd5d21.Holds := Evidence.check_sound fault_F_1c38dd5d21_ok

/-- staleAgency in LEY-27287 Art. 265: Obsolete institution 'CONASEV' cited in live Art. 265 of LEY-27287. Renombrada Superintendencia del Mercado de Valores - SMV (Ley N.° 29782, 2011) -/
def ev_F_45ded65273 : Evidence := Evidence.staleAgency "nido y formalidades que autorice o señale la " "CONASEV" "." "nido y formalidades que autorice o señale la CONASEV." "265.2 Las Obligaciones que se emitan dentro de los procesos de titulización de activos tendrán el conte" "" "265.2 Las Obligaciones que se emitan dentro de los procesos de titulización de activos tendrán el contenido y formalidades que autorice o señale la CONASEV."
theorem fault_F_45ded65273_ok : ev_F_45ded65273.check = true := by decide +kernel
theorem fault_F_45ded65273_holds : ev_F_45ded65273.Holds := Evidence.check_sound fault_F_45ded65273_ok

/-- staleAgency in LEY-27337 Art. 28: Obsolete institution 'PROMUDEH' cited in live Art. 28 of LEY-27337. Renombrado MIMDES (2002) y luego MIMP (2012) -/
def ev_F_69ac7b51e4 : Evidence := Evidence.staleAgency "omoción de la Mujer y del Desarrollo Humano (" "PROMUDEH" ") dirige el sistema como Ente Rector. La ejec" "omoción de la Mujer y del Desarrollo Humano (PROMUDEH) dirige el sistema como Ente Rector. La ejec" "El Ministerio de Pr" "ución de planes y programas, la aplicación de medidas de atención que coordina, así como la investigación tutelar y las medidas de protección, se ubican en el ámbito administrativo." "El Ministerio de Promoción de la Mujer y del Desarrollo Humano (PROMUDEH) dirige el sistema como Ente Rector. La ejecución de planes y programas, la aplicación de medidas de atención que coordina, así como la investigación tutelar y las medidas de protección, se ubican en el ámbito administrativo."
theorem fault_F_69ac7b51e4_ok : ev_F_69ac7b51e4.check = true := by decide +kernel
theorem fault_F_69ac7b51e4_holds : ev_F_69ac7b51e4.Holds := Evidence.check_sound fault_F_69ac7b51e4_ok

/-- staleAgency in LEY-27337 Art. 37: Obsolete institution 'PROMUDEH' cited in live Art. 37 of LEY-27337. Renombrado MIMDES (2002) y luego MIMP (2012) -/
def ev_F_b2627c5b1a : Evidence := Evidence.staleAgency "El " "PROMUDEH" " promueve y coordina los programas de prevenc" "El PROMUDEH promueve y coordina los programas de prevenc" "" "ión, tratamiento y rehabilitación de estos niños y adolescentes entre los sectores público y privado." "El PROMUDEH promueve y coordina los programas de prevención, tratamiento y rehabilitación de estos niños y adolescentes entre los sectores público y privado."
theorem fault_F_b2627c5b1a_ok : ev_F_b2627c5b1a.check = true := by decide +kernel
theorem fault_F_b2627c5b1a_holds : ev_F_b2627c5b1a.Holds := Evidence.check_sound fault_F_b2627c5b1a_ok

/-- staleAgency in LEY-27809 Art. 133: Obsolete institution 'Consejo Nacional de la Magistratura' cited in live Art. 133 of LEY-27809. Reemplazado por la Junta Nacional de Justicia (Ley N.° 30904, 2019) -/
def ev_F_d261337630 : Evidence := Evidence.staleAgency " deberá poner lo actuado en conocimiento del " "Consejo Nacional de la Magistratura" ", así como de la Oficina de Control de la Mag" " deberá poner lo actuado en conocimiento del Consejo Nacional de la Magistratura, así como de la Oficina de Control de la Mag" "133.3 En los casos de las resoluciones judiciales referidas a acciones de garantía o medidas cautelares en materia concursal que no hayan sido expedidas por los órganos jurisdiccionales señalados en el numeral 133.1 precedente, o que hayan sido tramitadas en vías procesales distintas a la indicada en el numeral 133.2 precedente, el INDECOPI" "istratura respectiva para que de oficio inicie el proceso disciplinario correspondiente." "133.3 En los casos de las resoluciones judiciales referidas a acciones de garantía o medidas cautelares en materia concursal que no hayan sido expedidas por los órganos jurisdiccionales señalados en el numeral 133.1 precedente, o que hayan sido tramitadas en vías procesales distintas a la indicada en el numeral 133.2 precedente, el INDECOPI deberá poner lo actuado en conocimiento del Consejo Nacional de la Magistratura, así como de la Oficina de Control de la Magistratura respectiva para que de oficio inicie el proceso disciplinario correspondiente."
theorem fault_F_d261337630_ok : ev_F_d261337630.check = true := by decide +kernel
theorem fault_F_d261337630_holds : ev_F_d261337630.Holds := Evidence.check_sound fault_F_d261337630_ok

/-- staleAgency in LEY-30057 Art. 52: Obsolete institution 'Consejo Nacional de la Magistratura' cited in live Art. 52 of LEY-30057. Reemplazado por la Junta Nacional de Justicia (Ley N.° 30904, 2019) -/
def ev_F_4fc9474adf : Evidence := Evidence.staleAgency "5) Miembros del " "Consejo Nacional de la Magistratura" "." "5) Miembros del Consejo Nacional de la Magistratura." "" "" "5) Miembros del Consejo Nacional de la Magistratura."
theorem fault_F_4fc9474adf_ok : ev_F_4fc9474adf.check = true := by decide +kernel
theorem fault_F_4fc9474adf_holds : ev_F_4fc9474adf.Holds := Evidence.check_sound fault_F_4fc9474adf_ok

/-- missingArt in DL-654 Art. 114: Cites Art. 285 of CON-1993, which does not exist in CON-1993 -/
def ev_F_5a367821fa : Evidence := Evidence.missingArt law_CON_1993 "285" "Artículo 114.- El personal de seguridad se rige por un reglamento especial. Porta armas reglamentarias para el cumplimiento de sus " "funciones, observándose lo dispuesto por el artículo 285 de la Constitución Política del Perú." "" "Artículo 114.- El personal de seguridad se rige por un reglamento especial. Porta armas reglamentarias para el cumplimiento de sus funciones, observándose lo dispuesto por el artículo 285 de la Constitución Política del Perú."
theorem fault_F_5a367821fa_ok : ev_F_5a367821fa.check = true := by decide +kernel
theorem fault_F_5a367821fa_holds : ev_F_5a367821fa.Holds := Evidence.check_sound fault_F_5a367821fa_ok

/-- missingArt in LEY-26702 Art. 95: Cites Art. 249 of DL-635, which does not exist in DL-635 -/
def ev_F_d58a04f4ca : Evidence := Evidence.missingArt law_DL_635 "249" "reserva también es aplicable a los terceros considerados en el numeral 3 del Artículo 99. La infracción de esta obligación se considera falta grave sin perjuicio " "de la responsabilidad que determina el Artículo 249 del Código Penal.\"" "" "reserva también es aplicable a los terceros considerados en el numeral 3 del Artículo 99. La infracción de esta obligación se considera falta grave sin perjuicio de la responsabilidad que determina el Artículo 249 del Código Penal.\""
theorem fault_F_d58a04f4ca_ok : ev_F_d58a04f4ca.check = true := by decide +kernel
theorem fault_F_d58a04f4ca_holds : ev_F_d58a04f4ca.Holds := Evidence.check_sound fault_F_d58a04f4ca_ok

/-- repealedArt in DL-295 Art. 549: Cites Art. 580 of DL-295, which is repealed in SPIJ -/
def ev_F_6fe3ed81eb : Evidence := Evidence.repealedArt law_DL_295 596 "580" "4.- Por cesar la incapacidad " "del padre o de la madre en el caso del artículo 580.\n5.- Por ingresar el menor bajo la patria potestad." "" "4.- Por cesar la incapacidad del padre o de la madre en el caso del artículo 580.\n5.- Por ingresar el menor bajo la patria potestad."
theorem fault_F_6fe3ed81eb_ok : ev_F_6fe3ed81eb.check = true := by decide +kernel
theorem fault_F_6fe3ed81eb_holds : ev_F_6fe3ed81eb.Holds := Evidence.check_sound fault_F_6fe3ed81eb_ok

/-- repealedArt in RM-010-93-JUS Art. 478: Cites Art. 471 of RM-010-93-JUS, which is repealed in SPIJ -/
def ev_F_ca16afbcd3 : Evidence := Evidence.repealedArt law_RM_010_93_JUS 482 "471" "10. Cincuenta días para la realización de la audiencia de " "pruebas, conforme al segundo párrafo del Artículo 471.\n11. Diez días contados desde realizada la audiencia de pruebas, para la realización" " de las audiencias especial y complementaria, de ser el caso." "10. Cincuenta días para la realización de la audiencia de pruebas, conforme al segundo párrafo del Artículo 471.\n11. Diez días contados desde realizada la audiencia de pruebas, para la realización de las audiencias especial y complementaria, de ser el caso."
theorem fault_F_ca16afbcd3_ok : ev_F_ca16afbcd3.check = true := by decide +kernel
theorem fault_F_ca16afbcd3_holds : ev_F_ca16afbcd3.Holds := Evidence.check_sound fault_F_ca16afbcd3_ok

/-- repealedLaw in LEY-32069 Art. 92: In-force article cites TUO anterior de la Ley Nº 27444 (D.S. Nº 004-2019-JUS, derogado) (repealed by DS-006-2026-JUS) -/
def ev_F_06ac0bedae : Evidence := Evidence.repealedLaw law_DS_004_2019_JUS "dentro del marco de lo establecido en el capítulo III, Procedimiento Sancionador, del Título IV del Texto Único Ordenado de la Ley 27444, Ley del Procedimiento " "Administrativo General, aprobado mediante Decreto Supremo 004-2019-JUS, de acuerdo a cada tipo infractor." " El Tribunal de Contrataciones Públicas debe motivar su decisión cuando se pronuncia sobre estos aspectos." "dentro del marco de lo establecido en el capítulo III, Procedimiento Sancionador, del Título IV del Texto Único Ordenado de la Ley 27444, Ley del Procedimiento Administrativo General, aprobado mediante Decreto Supremo 004-2019-JUS, de acuerdo a cada tipo infractor. El Tribunal de Contrataciones Públicas debe motivar su decisión cuando se pronuncia sobre estos aspectos."
theorem fault_F_06ac0bedae_ok : ev_F_06ac0bedae.check = true := by decide +kernel
theorem fault_F_06ac0bedae_holds : ev_F_06ac0bedae.Holds := Evidence.check_sound fault_F_06ac0bedae_ok

/-- unbalancedDelims in OR-UCAYALI-H1458887 Art. 1: Unbalanced parentheses in Art. 1 of OR-UCAYALI-H1458887 -/
def ev_F_65d443937b : Evidence := Evidence.unbalancedDelims "Nivel nacional (secto-"
theorem fault_F_65d443937b_ok : ev_F_65d443937b.check = true := by decide +kernel
theorem fault_F_65d443937b_holds : ev_F_65d443937b.Holds := Evidence.check_sound fault_F_65d443937b_ok

end PeLaw.Faults.F05
