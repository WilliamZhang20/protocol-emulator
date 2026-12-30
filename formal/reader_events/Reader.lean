import Std.Tactic.BVDecide

-- NETLIST

-- Bits 1..5 select two L0 outputs and enable the local path. Bits 6..9 are L0.
def tap (i : BitVec 17) (sel : BitVec 2) : Bool :=
  if sel == 0 then i[6] else if sel == 1 then i[7] else if sel == 2 then i[8] else i[9]

def contract (i : BitVec 17) (q : BitVec 4) : BitVec 6 :=
  let commit := tap i (i.extractLsb' 1 2)
  let retry := tap i (i.extractLsb' 3 2)
  let active := i[10] && !i[11] && !i[12] -- reserved, no new start or error
  let blocked := i[13] || i[14] -- reader busy or a buffered byte remains
  let decision : BitVec 2 :=
    if !active then 0
    else if q[2] || (commit && !q[0]) then 1
    else if q[3] || (retry && !q[1]) then 2
    else 0
  if !i[5] then i.extractLsb' 15 2 ++ 0#4
  else if !i[0] then 0
  else (if blocked then 0#2 ++ decision else decision ++ 0#2) ++
    BitVec.ofBool retry ++ BitVec.ofBool commit

theorem oneStep (i : BitVec 17) (q : BitVec 4) : net i q = contract i q := by
  unfold net contract tap
  bv_decide

def trace (step : BitVec 17 → BitVec 4 → BitVec 6) (q : BitVec 4) :
    List (BitVec 17) → List (BitVec 2)
  | [] => []
  | i :: rest =>
    let r := step i q
    r.extractLsb' 4 2 :: trace step (r.extractLsb' 0 4) rest

theorem everyTrace (q : BitVec 4) (xs : List (BitVec 17)) :
    trace net q xs = trace contract q xs := by
  rw [show net = contract by exact funext fun i => funext (oneStep i)]
