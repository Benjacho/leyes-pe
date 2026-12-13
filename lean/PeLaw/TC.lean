import PeLaw.Kernel
import PeLaw.Hierarchy

/-!
# PeLaw.TC: formal model of Tribunal Constitucional (Peru) rulings and binding precedents

Hand-written constitutional-control overlay for `leyes-pe v0.4.0` (Crafter Research, Lima).
Layered strictly on top of `PeLaw.Kernel` and `PeLaw.Hierarchy` without modifying either:
a TC ruling invalidates a norm (`Const. 1993, arts. 103 and 204`), rather than displacing it
by statutory rank. Cryptographic PDF/text SHA-256 verification against the downloaded files
is enforced by `py/tc/fetch.py --check` and `py/tc/gate.py`; inside Lean, `Source.wf` checks
hex-digest well-formedness.

Constitutional and statutory basis (all witnessed against SPIJ in `PeLaw.TCCases`):
* Constitución Política del Perú (1993):
  - Art. 103: distinguishes legislative repeal from ceasing to have effect via TC ruling.
  - Art. 200 inc. 4: norms with rango de ley subject to acción de inconstitucionalidad.
  - Art. 204: ruling takes effect the day after publication in El Peruano, non-retroactive.
  - Art. 74 (last paragraph): tax-law temporal modulation exception.
* Ley N.° 28301 (LOTC), art. 5: quorum of 5 members; 5 affirmative votes required to declare
  unconstitutionality (4 of 7 renders the claim `infundada`).
* Ley N.° 31307 (Nuevo Código Procesal Constitucional, mod. Ley N.° 32153):
  - Art. VI TP: binding precedents require Pleno + 5 affirmative votes since 2021-07-24.
  - Art. 77: unconstitutionality by connection (`conexidad`) extends only alongside a primary
    unconstitutionality declaration.
  - Art. 80: general effects from day after El Peruano publication; tax modulation.
  - Art. 82: non-revival (`no reviviscencia`) of norms previously repealed by the expelled norm.

All proofs are checked strictly by Lean's kernel (`decide +kernel` + `omega`; zero `sorry`,
zero `native_decide`).
-/

namespace PeLaw.TC

open PeLaw PeLaw.Hierarchy

/-- Leap year predicate for calendar validation on `YYYYMMDD` dates. -/
def isLeap (y : Nat) : Bool :=
  (y % 4 == 0 && y % 100 != 0) || y % 400 == 0

/-- Number of days in month `m` of year `y`. -/
def monthLen (y m : Nat) : Nat :=
  if m == 2 then (if isLeap y then 29 else 28)
  else if m == 4 || m == 6 || m == 9 || m == 11 then 30
  else 31

/-- Calendar validity for an integer date encoded as `YYYYMMDD`. -/
def validDate (d : Nat) : Bool :=
  let y := d / 10000
  let m := (d / 100) % 100
  let dd := d % 100
  1900 ≤ y && y ≤ 2199 && 1 ≤ m && m ≤ 12 && 1 ≤ dd && dd ≤ monthLen y m

/-- Next calendar day on a `YYYYMMDD` date (rolls month and year boundaries properly). -/
def nextDay (d : Nat) : Nat :=
  let y := d / 10000
  let m := (d / 100) % 100
  let dd := d % 100
  if dd < monthLen y m then d + 1
  else if m < 12 then y * 10000 + (m + 1) * 100 + 1
  else (y + 1) * 10000 + 101

/-- Five affirmative votes required by Ley N.° 28301 art. 5 and Ley N.° 31307 art. VI TP. -/
def quorumPI : Nat := 5

/-- Maximum full bench of the Peruvian Tribunal Constitucional. -/
def benchMax : Nat := 7

/-- Entry into force of Ley N.° 31307 (day after 2021-07-23 El Peruano publication). -/
def ley31307Effective : Nat := 20210724

/-- Constitutional proceeding type in Peru. -/
inductive ProcKind
  | pi   -- Proceso de inconstitucionalidad (AI / PI)
  | pa   -- Proceso de amparo (AA / PA)
  | phc  -- Hábeas corpus (HC / PHC)
  | phd  -- Hábeas data (HD / PHD)
  | pc   -- Proceso de cumplimiento (AC / PC)
  | pcc  -- Proceso competencial (CC / PCC)
  deriving DecidableEq, Repr, Inhabited

/-- Canonical TC docket identifier. -/
structure Exp where
  num : Nat
  year : Nat
  kind : ProcKind
  deriving DecidableEq, Repr, Inhabited

/-- Cryptographic provenance of the official TC ruling and its extracted fallo text. -/
structure Source where
  url : String
  pdfSha256 : String
  textSha256 : String
  deriving Repr, Inhabited

def isHex (c : Char) : Bool :=
  c.isDigit || ('a' ≤ c && c ≤ 'f')

def Source.wf (s : Source) : Bool :=
  s.pdfSha256.toList.length == 64 && s.pdfSha256.toList.all isHex &&
  s.textSha256.toList.length == 64 && s.textSha256.toList.all isHex

/-- Versioned statutory unit: `(norm, unit)` with textual version effective since `since` (`YYYYMMDD`).
Prevents an earlier TC expulsion from expelling a later legislative re-enactment of the same article. -/
structure UnitV where
  norm : String
  unit : String
  since : Nat
  tier : Option Tier
  deriving DecidableEq, Repr, Inhabited

/-- Extent of an unconstitutionality declaration: full unit or verbatim expelled phrase. -/
inductive Extent
  | whole
  | phrase (q : VerbatimQuote)
  deriving Repr

/-- Per-count legal effect of a TC ruling on one statutory unit. -/
inductive Verdict
  | expelled (e : Extent)
  | interpreted (reading : VerbatimQuote)
  | upheld
  deriving Repr

/-- Any unconstitutionality expulsion (whole unit or partial phrase); both require >= 5 votes. -/
def Verdict.isExpel : Verdict → Bool
  | .expelled _ => true
  | _ => false

/-- Full-unit expulsion (removes the entire statutory unit from force). -/
def Verdict.isExpelWhole : Verdict → Bool
  | .expelled .whole => true
  | _ => false

/-- Partial phrase expulsion (keeps the remaining text of the statutory unit in force). -/
def Verdict.isExpelPhrase : Verdict → Bool
  | .expelled (.phrase _) => true
  | _ => false

/-- One operative count (`extremo`) of a `PI/TC` ruling. Votes are tracked per count. -/
structure Count where
  target : UnitV
  votesUnconst : Nat
  verdict : Verdict
  conexidad : Bool := false
  deriving Repr

/-- Formal model of a Proceso de Inconstitucionalidad (`PI/TC`) ruling. -/
structure PIRuling where
  exp : Exp
  src : Source
  pub : Nat
  effectiveFrom : Nat
  bench : Nat
  tax74 : Bool
  retroFrom : Option Nat
  counts : List Count
  deriving Repr

/-- Well-formedness of one operative count (LOTC art. 5):
  * `votesUnconst <= bench`
  * an expulsion requires `>= 5` votes; non-expelling verdicts (`upheld`/`interpreted`) have `< 5` votes for unconstitutionality
  * non-conexidad targets must have `rangoLey` (Const. art. 200 inc. 4). -/
def Count.wf (bench : Nat) (c : Count) : Bool :=
  c.votesUnconst ≤ bench &&
  (if c.verdict.isExpel then quorumPI ≤ c.votesUnconst else c.votesUnconst < quorumPI) &&
  (c.conexidad || c.target.tier == some .rangoLey)

/-- Well-formedness of a `PI/TC` ruling:
  * proceeding is `.pi`, valid hex hashes, valid dates, `5 <= bench <= 7`, `nextDay pub <= effectiveFrom`
  * retroactive start requires `tax74 = true` (Const. art. 74 / Ley 31307 art. 80)
  * every count satisfies `Count.wf` and `target.since <= pub`
  * if any count relies on `conexidad` (Ley 31307 art. 77), at least one primary non-conexidad expelling count exists. -/
def PIRuling.wf (r : PIRuling) : Bool :=
  r.exp.kind == .pi &&
  r.src.wf &&
  validDate r.pub &&
  validDate r.effectiveFrom &&
  quorumPI ≤ r.bench &&
  r.bench ≤ benchMax &&
  nextDay r.pub ≤ r.effectiveFrom &&
  (r.retroFrom.isNone || r.tax74) &&
  r.counts.all (Count.wf r.bench) &&
  r.counts.all (fun c => c.target.since ≤ r.pub) &&
  (!r.counts.any (fun c => c.conexidad) || r.counts.any (fun c => !c.conexidad && c.verdict.isExpel))

/-- Whether `r` declares any unconstitutionality (whole or phrase) against `u`. -/
def PIRuling.expelsAny (r : PIRuling) (u : UnitV) : Bool :=
  r.counts.any (fun c => c.verdict.isExpel && c.target == u)

/-- Whether `r` expels the entire unit `u` (`.expelled .whole`). -/
def PIRuling.expelsUnitWhole (r : PIRuling) (u : UnitV) : Bool :=
  r.counts.any (fun c => c.verdict.isExpelWhole && c.target == u)

/-- Whether `r` expels a partial phrase inside `u` (`.expelled (.phrase _)`), leaving the rest of `u` live. -/
def PIRuling.expelsPhraseInUnit (r : PIRuling) (u : UnitV) : Bool :=
  r.counts.any (fun c => c.verdict.isExpelPhrase && c.target == u)

def PIRuling.start (r : PIRuling) : Nat :=
  r.retroFrom.getD r.effectiveFrom

/-- Whether `u` as a whole unit has been expelled by a well-formed `PI/TC` ruling on date `d`. -/
def expelledAt (rs : List PIRuling) (u : UnitV) (d : Nat) : Bool :=
  rs.any (fun r => r.wf && r.expelsUnitWhole u && r.start ≤ d)

/-- Whether `u` carries an expelled phrase (partial expulsion) from a well-formed `PI/TC` ruling on date `d`. -/
def hasExpelledPhraseAt (rs : List PIRuling) (u : UnitV) (d : Nat) : Bool :=
  rs.any (fun r => r.wf && r.expelsPhraseInUnit u && r.start ≤ d)

/-- Legislative repeal event (Const. art. 103). Independent of `PIRuling` so non-revival holds by construction. -/
structure Repeal where
  target : UnitV
  by_ : UnitV
  on : Nat
  deriving DecidableEq, Repr

def repealedAt (reps : List Repeal) (u : UnitV) (d : Nat) : Bool :=
  reps.any (fun x => x.target == u && x.on ≤ d)

/-- Effective whole-unit validity of statutory version `u` on date `d`:
enacted, not legislatively repealed, and not wholly expelled by a well-formed `PI/TC` ruling.
Partial phrase expulsions keep `u` live and are tracked separately via `hasExpelledPhraseAt`. -/
def liveAt (reps : List Repeal) (rs : List PIRuling) (u : UnitV) (d : Nat) : Bool :=
  u.since ≤ d && !repealedAt reps u d && !expelledAt rs u d

/-- Provision wrapped with textual version date for TC-aware conflict resolution. -/
structure ProvTC where
  p : Prov
  since : Nat
  deriving DecidableEq, Repr

def ProvTC.key (x : ProvTC) : UnitV :=
  ⟨x.p.norm, x.p.unit, x.since, x.p.tier⟩

/-- Outcome of resolving a conflict between two provisions under TC supervision. -/
inductive Resolution
  | displaces (c : Criterion)
  | winnerExpelled
  | loserExpelled
  | unresolved
  deriving DecidableEq, Repr

/-- Conservative TC wrapper over `PeLaw.Hierarchy.defeats` (only well-formed whole-unit expulsions invalidate). -/
def defeatsTC (rs : List PIRuling) (d : Nat) (sp : List ((String × String) × (String × String)))
    (a b : ProvTC) : Resolution :=
  if expelledAt rs a.key d then .winnerExpelled
  else if expelledAt rs b.key d then .loserExpelled
  else match defeats sp a.p b.p with
    | some c => .displaces c
    | none => .unresolved

/-- Role of a TC decision node in the precedent graph. -/
inductive NodeKind
  | bindingPrecedent     -- Express Art. VI TP (former Art. VII) binding precedent rule
  | modifyingDecision    -- Pleno decision overruling an earlier binding precedent
  | clarifyingDecision   -- Jurisprudential clarification (e.g. Cruz Llamos); not a standalone binding precedent
  deriving DecidableEq, Repr

/-- One rule-level TC decision node in the precedent graph. -/
structure PrecRule where
  exp : Exp
  fj : String
  pub : Nat
  kind : NodeKind := .bindingPrecedent
  votes : Option Nat := none
  rule : VerbatimQuote
  deriving Repr

/-- Relationship between two TC precedent graph nodes. -/
inductive EdgeKind
  | overrules
  | specifies
  deriving DecidableEq, Repr

structure Edge where
  kind : EdgeKind
  newer : Nat
  older : Nat
  deriving DecidableEq, Repr

structure PrecGraph where
  rules : List PrecRule
  edges : List Edge
  deriving Repr

/-- Well-formedness of a TC precedent graph:
  * every node has a valid publication date
  * post-Ley 31307 binding precedents and overruling decisions (`pub >= 20210724`) carry `>= 5` votes (art. VI TP)
  * every edge descends strictly in publication date and targets an earlier `bindingPrecedent`. -/
def PrecGraph.wf (g : PrecGraph) : Bool :=
  g.rules.all (fun r =>
    validDate r.pub &&
    (r.kind == .clarifyingDecision || r.pub < ley31307Effective || quorumPI ≤ r.votes.getD 0)) &&
  g.edges.all (fun e =>
    match listNth g.rules e.newer, listNth g.rules e.older with
    | some n, some o => o.pub < n.pub && o.kind == .bindingPrecedent && n.exp.kind != .pcc
    | _, _ => false)

/-- Whether node `i` is a binding precedent on date `d`:
graph is well-formed, node is `.bindingPrecedent`, published before `d`, and not overruled before `d`. -/
def PrecGraph.bindingAt (g : PrecGraph) (i d : Nat) : Bool :=
  g.wf &&
  match listNth g.rules i with
  | none => false
  | some r =>
    r.kind == .bindingPrecedent &&
    r.pub < d && !(g.edges.any fun e =>
      e.kind == .overrules && e.older == i &&
      match listNth g.rules e.newer with
      | some n => n.pub < d
      | none => false)

/-- Reachability along directed edges in a precedent graph (newer -> older). -/
inductive Reach (g : PrecGraph) : Nat → Nat → Prop
  | step {u v : Nat} (e : Edge) : e ∈ g.edges → e.newer = u → e.older = v → Reach g u v
  | trans {u v w : Nat} : Reach g u v → Reach g v w → Reach g u w

/-- Witness that an official SPIJ article or bill still reproduces a verbatim phrase expelled by the TC.
`tPre`/`tPost` bind `spijArtQ.quote` directly as a verbatim substring of `tcFalloQ.quote`, so unrelated
quotes can never pass. -/
inductive TCEvidence
  | spijPrintsExpelled (tcFalloQ spijArtQ : VerbatimQuote) (tPre tPost : String)
  | billReplicatesExpelled (billQ tcExpelledQ : VerbatimQuote) (tPre tPost : String)
  deriving Repr

def TCEvidence.check : TCEvidence → Bool
  | .spijPrintsExpelled tcQ spijQ tPre tPost =>
      tcQ.check && spijQ.check && checkSplit tPre spijQ.quote tPost tcQ.quote
  | .billReplicatesExpelled billQ expQ tPre tPost =>
      billQ.check && expQ.check && checkSplit tPre billQ.quote tPost expQ.quote

def TCEvidence.Holds : TCEvidence → Prop
  | .spijPrintsExpelled tcQ spijQ _ _ => tcQ.Holds ∧ spijQ.Holds ∧ SubstringOf spijQ.quote tcQ.quote
  | .billReplicatesExpelled billQ expQ _ _ => billQ.Holds ∧ expQ.Holds ∧ SubstringOf billQ.quote expQ.quote

theorem TCEvidence.check_sound {e : TCEvidence} (h : e.check = true) : e.Holds := by
  cases e with
  | spijPrintsExpelled tcQ spijQ tPre tPost =>
    simp only [TCEvidence.check, Bool.and_eq_true] at h
    exact ⟨VerbatimQuote.check_sound h.1.1, VerbatimQuote.check_sound h.1.2, checkSplit_sound h.2⟩
  | billReplicatesExpelled billQ expQ tPre tPost =>
    simp only [TCEvidence.check, Bool.and_eq_true] at h
    exact ⟨VerbatimQuote.check_sound h.1.1, VerbatimQuote.check_sound h.1.2, checkSplit_sound h.2⟩

/-- Spanish numerals relevant to constitutional quorum proofs (`LEY-28301` art. 5). -/
def tcNumeral : String → Option Nat
  | "cinco" => some 5
  | "siete" => some 7
  | _ => none

/-! ## General constitutional invariants (T1 to T7 + regressions) -/

/-- Auxiliary calendar bound: every month has at most 31 days. -/
theorem monthLen_le_31 (y m : Nat) : monthLen y m ≤ 31 := by
  unfold monthLen
  split
  · split <;> omega
  · split <;> omega

/-- Auxiliary calendar lemma: `nextDay d` is always strictly greater than `d` for any valid `YYYYMMDD`. -/
theorem lt_nextDay {d : Nat} (h : validDate d = true) : d < nextDay d := by
  unfold validDate at h
  unfold nextDay
  simp only [Bool.and_eq_true, decide_eq_true_eq] at h
  rcases h with ⟨⟨⟨⟨⟨_, _⟩, hm1⟩, hm12⟩, hd1⟩, hdmax⟩
  have hml : monthLen (d / 10000) (d / 100 % 100) ≤ 31 := monthLen_le_31 _ _
  dsimp only
  split
  · omega
  · split <;> omega

/-- T1: Any expulsion (whole or phrase) in a well-formed `PI/TC` ruling has `>= 5` affirmative votes (LOTC art. 5). -/
theorem expel_requires_quorum {r : PIRuling} {u : UnitV}
    (hwf : r.wf = true) (hexp : r.expelsAny u = true) :
    ∃ c ∈ r.counts, c.target = u ∧ quorumPI ≤ c.votesUnconst := by
  unfold PIRuling.wf at hwf
  simp only [Bool.and_eq_true] at hwf
  have hall := List.all_eq_true.mp hwf.1.1.2
  unfold PIRuling.expelsAny at hexp
  rcases List.any_eq_true.mp hexp with ⟨c, hc_mem, hc_match⟩
  simp only [Bool.and_eq_true, beq_iff_eq] at hc_match
  have hc_wf := hall c hc_mem
  unfold Count.wf at hc_wf
  simp only [Bool.and_eq_true, hc_match.1, ↓reduceIte, decide_eq_true_eq] at hc_wf
  exact ⟨c, hc_mem, hc_match.2, hc_wf.1.2⟩

/-- T2: Below-quorum counts (e.g. 4 of 7 votes) can never expel any unit or phrase (LOTC art. 5). -/
theorem below_quorum_never_expels {r : PIRuling} {u : UnitV}
    (hwf : r.wf = true)
    (hlow : ∀ c ∈ r.counts, c.target = u → c.votesUnconst < quorumPI) :
    r.expelsAny u = false := by
  cases hexp : r.expelsAny u with
  | false => rfl
  | true =>
    rcases expel_requires_quorum hwf hexp with ⟨c, hmem, htar, hge⟩
    have hlt := hlow c hmem htar
    omega

/-- T3: Non-retroactivity (Const. art. 204): without tax art. 74 modulation, expulsion takes effect strictly after publication. -/
theorem no_retroactivity {rs : List PIRuling} {u : UnitV} {d : Nat}
    (hntax : ∀ r ∈ rs, r.tax74 = false)
    (hexp : expelledAt rs u d = true) :
    ∃ r ∈ rs, r.expelsUnitWhole u = true ∧ r.pub < d := by
  unfold expelledAt at hexp
  rcases List.any_eq_true.mp hexp with ⟨r, hmem, hr⟩
  simp only [Bool.and_eq_true, decide_eq_true_eq] at hr
  have hrwf : r.wf = true := hr.1.1
  have hrntax : r.tax74 = false := hntax r hmem
  unfold PIRuling.wf at hrwf
  simp only [Bool.and_eq_true, decide_eq_true_eq] at hrwf
  rcases hrwf with ⟨⟨⟨⟨⟨⟨⟨⟨⟨⟨_, _⟩, hval⟩, _⟩, _⟩, _⟩, hnext⟩, hretro⟩, _⟩, _⟩, _⟩
  have hretro_or : r.retroFrom.isNone = true ∨ r.tax74 = true := by
    simpa [Bool.or_eq_true] using hretro
  have hnone : r.retroFrom = none := by
    cases hretro_or with
    | inl hn => cases hrf : r.retroFrom <;> simp_all
    | inr ht => simp [hrntax] at ht
  have hstart : r.start = r.effectiveFrom := by simp [PIRuling.start, hnone]
  have hlt : r.pub < nextDay r.pub := lt_nextDay hval
  exact ⟨r, hmem, hr.1.2, by omega⟩

/-- T4: Non-revival (Ley N.° 31307 art. 82): even if the repealing statute `x.by_` is itself expelled by the TC,
the previously repealed target `x.target` does not regain validity. -/
theorem no_revival_when_repealer_expelled {reps : List Repeal} {rs : List PIRuling} {x : Repeal} {u : UnitV} {d : Nat}
    (hx : x ∈ reps) (ht : x.target = u) (hon : x.on ≤ d) (_hexp : expelledAt rs x.by_ d = true) :
    liveAt reps rs u d = false := by
  have hrep : repealedAt reps u d = true := by
    unfold repealedAt
    apply List.any_eq_true.mpr
    exact ⟨x, hx, by simp [ht, hon]⟩
  simp [liveAt, hrep]

/-- Permanent repeal: any repealed unit remains non-live regardless of TC rulings. -/
theorem repeal_is_permanent (reps : List Repeal) (rs : List PIRuling) (u : UnitV) (d : Nat)
    (hrep : repealedAt reps u d = true) :
    liveAt reps rs u d = false := by
  simp [liveAt, hrep]

/-- Partial phrase expulsions keep the remaining statutory unit live (Const. art. 204 "en todo o en parte"). -/
theorem phrase_expulsion_keeps_unit_live (reps : List Repeal) (r : PIRuling) (rs : List PIRuling) (u : UnitV) (d : Nat)
    (hphrase : ∀ c ∈ r.counts, c.target = u → c.verdict.isExpelWhole = false) :
    liveAt reps (r :: rs) u d = liveAt reps rs u d := by
  have hnw : r.expelsUnitWhole u = false := by
    unfold PIRuling.expelsUnitWhole
    apply List.any_eq_false.mpr
    intro c hc
    cases hEq : (c.target == u)
    · simp
    · have htu : c.target = u := beq_iff_eq.mp hEq
      simp [hphrase c hc htu]
  simp [liveAt, expelledAt, hnw]

/-- Adding more TC rulings can never revive a previously non-live unit (monotonicity). -/
theorem liveAt_mono_rulings (reps : List Repeal) (rs rs' : List PIRuling) (u : UnitV) (d : Nat)
    (hlive : liveAt reps (rs ++ rs') u d = true) :
    liveAt reps rs u d = true := by
  unfold liveAt expelledAt at *
  simp only [Bool.and_eq_true, Bool.not_eq_true', List.any_append, Bool.or_eq_false_iff] at *
  exact ⟨hlive.1, hlive.2.1⟩

/-- T5: Conservative extension of `Hierarchy.defeats`: when neither provision is wholly TC-expelled, outcomes match identically. -/
theorem defeatsTC_conservative (rs : List PIRuling) (d : Nat)
    (sp : List ((String × String) × (String × String))) (a b : ProvTC)
    (ha : expelledAt rs a.key d = false) (hb : expelledAt rs b.key d = false) :
    defeatsTC rs d sp a b = match defeats sp a.p b.p with
      | some c => .displaces c
      | none => .unresolved := by
  simp [defeatsTC, ha, hb]

/-- An expelled provision can never displace another provision. -/
theorem expelled_never_defeats (rs : List PIRuling) (d : Nat)
    (sp : List ((String × String) × (String × String))) (a b : ProvTC)
    (ha : expelledAt rs a.key d = true) :
    defeatsTC rs d sp a b = .winnerExpelled := by
  simp [defeatsTC, ha]

/-- Asymmetry inherited from `Hierarchy.defeats_asymm`. -/
theorem defeatsTC_asymm (rs : List PIRuling) (d : Nat)
    (sp : List ((String × String) × (String × String))) (a b : ProvTC) (c : Criterion)
    (h : defeatsTC rs d sp a b = .displaces c) :
    defeatsTC rs d sp b a = .unresolved := by
  unfold defeatsTC at h ⊢
  cases ha : expelledAt rs a.key d
  · cases hb : expelledAt rs b.key d
    · simp only [ha, hb, Bool.false_eq_true, ↓reduceIte] at h ⊢
      cases hd : defeats sp a.p b.p with
      | none => simp [hd] at h
      | some c' =>
        have hba := defeats_asymm sp a.p b.p c' hd
        simp [hba]
    · simp [ha, hb] at h
  · simp [ha] at h

/-- T6: Interpretive and upheld (`infundada`) rulings never alter statutory validity. -/
theorem non_expelling_inert (reps : List Repeal) (r : PIRuling) (rs : List PIRuling) (u : UnitV) (d : Nat)
    (hinert : ∀ c ∈ r.counts, c.verdict.isExpel = false) :
    liveAt reps (r :: rs) u d = liveAt reps rs u d := by
  apply phrase_expulsion_keeps_unit_live
  intro c hc _
  have h0 := hinert c hc
  cases hv : c.verdict <;> simp [Verdict.isExpel, Verdict.isExpelWhole, hv] at h0 ⊢

/-- Ill-formed rulings (e.g. an amparo masquerading as a PI) never expel anything in `expelledAt`. -/
theorem ill_formed_never_expels (r : PIRuling) (u : UnitV) (d : Nat) (hbad : r.wf = false) :
    expelledAt [r] u d = false := by
  simp [expelledAt, hbad]

/-- Edge timestamps strictly decrease in any well-formed precedent graph. -/
theorem reach_pub_lt {g : PrecGraph} {u v : Nat} (hwf : g.wf = true) (hreach : Reach g u v) :
    ∃ ru rv, listNth g.rules u = some ru ∧ listNth g.rules v = some rv ∧ rv.pub < ru.pub := by
  induction hreach with
  | step e hmem hu hv =>
    unfold PrecGraph.wf at hwf
    simp only [Bool.and_eq_true] at hwf
    have he := List.all_eq_true.mp hwf.2 e hmem
    subst hu; subst hv
    cases hn : listNth g.rules e.newer with
    | none => simp [hn] at he
    | some rn =>
      cases ho : listNth g.rules e.older with
      | none => simp [hn, ho] at he
      | some ro =>
        simp [hn, ho] at he
        exact ⟨rn, ro, rfl, rfl, he.1.1⟩
  | trans _ _ ih1 ih2 =>
    rcases ih1 with ⟨ru, rv1, hnu, hnv1, hlt1⟩
    rcases ih2 with ⟨rv2, rw, hnv2, hnw, hlt2⟩
    have hveq : rv1 = rv2 := Option.some.inj (hnv1.symm.trans hnv2)
    subst hveq
    exact ⟨ru, rw, hnu, hnw, Nat.lt_trans hlt2 hlt1⟩

/-- T7a: Well-formed precedent graphs are strictly acyclic. -/
theorem precedent_acyclic {g : PrecGraph} {u : Nat} (hwf : g.wf = true) : ¬ Reach g u u := by
  intro h
  rcases reach_pub_lt hwf h with ⟨r1, r2, h1, h2, hlt⟩
  have heq : r1 = r2 := Option.some.inj (h1.symm.trans h2)
  subst heq
  exact Nat.lt_irrefl _ hlt

/-- T7b: Once an overruling precedent is published before `d`, the older rule ceases to be binding. -/
theorem overruled_not_binding {g : PrecGraph} {e : Edge} {rn : PrecRule} {d : Nat}
    (he : e ∈ g.edges) (hk : e.kind = .overrules)
    (hn : listNth g.rules e.newer = some rn) (hpub : rn.pub < d) :
    g.bindingAt e.older d = false := by
  unfold PrecGraph.bindingAt
  cases hwf : g.wf
  · rfl
  · cases ho : listNth g.rules e.older with
    | none => rfl
    | some ro =>
      have hany : (g.edges.any fun x =>
          x.kind == .overrules && x.older == e.older &&
          match listNth g.rules x.newer with
          | some n => n.pub < d
          | none => false) = true := by
        apply List.any_eq_true.mpr
        refine ⟨e, he, ?_⟩
        simp [hk, hn, hpub]
      simp [hany]

/-- Regression: a later legislative re-enactment (`u.since > r.pub`) survives an earlier `PI/TC` ruling. -/
theorem later_reenactment_survives {r : PIRuling} {u : UnitV}
    (hwf : r.wf = true) (hnewer : r.pub < u.since) :
    r.expelsAny u = false := by
  unfold PIRuling.wf at hwf
  simp only [Bool.and_eq_true] at hwf
  have hall := List.all_eq_true.mp hwf.1.2
  unfold PIRuling.expelsAny
  apply List.any_eq_false.mpr
  intro c hc
  have hle : c.target.since ≤ r.pub := by
    simpa [decide_eq_true_eq] using hall c hc
  intro hmatch
  simp only [Bool.and_eq_true, beq_iff_eq] at hmatch
  rw [hmatch.2] at hle
  omega

/-- Regression: a `PI/TC` ruling without conexidad can never target a bill (`tier = none`). -/
theorem pi_never_targets_bill {r : PIRuling} {c : Count}
    (hwf : r.wf = true) (hc : c ∈ r.counts) (hnc : c.conexidad = false) (hbill : c.target.tier = none) :
    False := by
  unfold PIRuling.wf at hwf
  simp only [Bool.and_eq_true] at hwf
  have hcwf := List.all_eq_true.mp hwf.1.1.2 c hc
  unfold Count.wf at hcwf
  simp [hnc, hbill] at hcwf

/-- Regression: under Ley N.° 31307 art. VI TP, any binding precedent or overruling decision since 2021-07-24 needs >= 5 votes. -/
theorem post_2021_precedent_requires_quorum {g : PrecGraph} {r : PrecRule}
    (hwf : g.wf = true) (hr : r ∈ g.rules) (hnotcl : r.kind ≠ .clarifyingDecision)
    (hpost : ley31307Effective ≤ r.pub) :
    quorumPI ≤ r.votes.getD 0 := by
  unfold PrecGraph.wf at hwf
  simp only [Bool.and_eq_true] at hwf
  have hrwf := List.all_eq_true.mp hwf.1 r hr
  simp only [Bool.and_eq_true, Bool.or_eq_true, beq_iff_eq, decide_eq_true_eq] at hrwf
  cases hrwf.2 with
  | inl hleft =>
    cases hleft with
    | inl hcl => exact absurd hcl hnotcl
    | inr hlt => omega
  | inr hge => exact hge

end PeLaw.TC
