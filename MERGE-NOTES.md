# Merge notes: `upstream/main` into `pulseopt`

These notes cover the merge commit `d26374dbc` on the local branch `pulseopt-cjh`.

| | Commit |
|---|---|
| `pulseopt` (john4255/OpenFUSIONToolkit-SOL-Currents) | `cbd459c0e` "Change gs_equils from allocatable to pointer" |
| `main` (OpenFUSIONToolkit/OpenFUSIONToolkit) | `098fda3d5` "Linear Algebra: Option to disable pre-factorization row permutation in native LU solvers (#508)" |
| Merge base | `02b4164ca` "Remove legacy Fortran mesh-specific implementations (#347)" |

`pulseopt` adds 62 commits and `main` adds 100 since the merge base.

## Background: what each side changed

**pulseopt** reworks the TokaMaker Grad-Shafranov solve so that several
equilibria can advance together (pulse optimization):

- `gs_solve` is split into a new `oft_gs_solver` type with `setup`
  (`create_gs_solver`), `step` (`gs_step`) and `delete` (`destroy_gs_solver`).
  `gs_solve` is now a thin loop over `gs_step` on `gs_factory%gs_solvers(1)`.
- `ierr` and `nl_its` moved from `gs_factory` to `oft_gs_solver`.
- The wrapper (`tokamaker_f.F90`) replaces `tMaker_obj%gs_equil` with
  `tMaker_obj%gs_equils(:)%eq` (`n_eq` equilibria) and adds `tokamaker_multistep`.
- In Python, `TokaMaker._tMaker_equil` is now a **list**, most `TokaMaker` methods
  take `eq_idx=0`, and there is a new `multistep()` method and a new
  `pulse_opt.optimize_trajectories`.

**main** added (among much else) toroidal-flux (`phi_n`) profiles and a
toroidal flux map, an internal bootstrap/sawtooth solver (`jphi-split-bootstrap`),
kinetic profiles, new guards in `gs_solve` against non-finite values and failed
flux-map updates (error codes -9/-10), HDF5 handle reuse, and coil mutual-inductance
symmetrization. Main's new code assumes a single equilibrium.

## Conflicts and how they were resolved

Textual conflicts were limited to four files, but some files that merged
without conflicts still needed fixes by hand (marked *no conflict* below).

### `src/physics/grad_shaf.F90`

pulseopt's split solver is kept. Main's `gs_solve` changes were ported into it
one by one:

| Main change (in old `gs_solve`) | Where it lives now |
|---|---|
| Refuse a non-finite initial flux (-10) | `create_gs_solver`, which now has an optional `ierr` and returns before allocating anything |
| `prof_failed` and `tmap_fails` reset | `create_gs_solver` |
| `torflux%update` + `count_tmap_fails` after the first flux-function update | `create_gs_solver` |
| At loop start: stop on `tmap_fails>=3` (-9) or `prof_failed` (-10) | Start of `gs_step` |
| Non-finite iterate / scale-factor check (-10) | `gs_step`, before "Check for scale issues" |
| Non-finite plasma bounds / O-point check (-10) | `gs_step`, after `gs_update_bounds` |
| `torflux%update` + `count_tmap_fails` each iteration | `gs_step` |
| Non-finite residual check (-10) | `gs_step`, after `nl_res` is computed |
| Do not converge while `tmap_fails>0` or `prof_failed` | `gs_step` convergence check |
| Out of iterations: -1, or -9 if map stale, or -10 if profile failed | `gs_solve` after the loop |
| `x_cut_skipped` warning | `gs_solve` after the loop |
| `err_reason` LEN 40 -> 80 | `gs_solve`, `gs_step` |

Supporting changes:

- New `oft_gs_solver%tmap_fails` member and `count_tmap_fails` type-bound procedure
  (`gs_solver_count_tmap_fails`), replacing main's internal subroutine.
- `gs_step` uses an internal `step_fail` helper to set `nl_its=-i`, `self%ierr` and
  `ierr` for the new failure exits.
- `gs_solve` handles a failed setup (it does not call `delete` on a solver that was
  never set up), and puts back the `oft_decrease_indent` after the loop. pulseopt
  had commented it out, so indentation grew with every solve.

### `src/python/wrappers/tokamaker_f.F90` (*no conflict*)

- Main's check in `tokamaker_solve` for missing `jphi-split-bootstrap` inputs
  referred to the removed `tMaker_obj%gs_equil`. It now uses `gs_equils(1)%eq`.
  Without this fix the file does not compile.
- `tokamaker_init_psi` passes `ierr` to `gs_solvers(eq_idx)%setup` and reports a
  setup failure in `error_str` (unless `init_psi` already reported an error).
- Main's new wrapper routines take an equilibrium pointer
  (`tokamaker_equil_ccast`), so they work unchanged with multiple equilibria.

### `src/python/OpenFUSIONToolkit/TokaMaker/_core.py`

- Main's new `TokaMaker` methods follow the pulseopt pattern: they take `eq_idx=0`
  and call `self._tMaker_equil[eq_idx]`. The methods are `load_kinetic_profiles`,
  `set_kinetic_profiles`, `boot_reset`, `set_boot_ops`, `get_boot_profs`,
  `get_torflux_map`, `get_fsa`, `sauter_fc` (main's `return_eps` signature), and
  `save_ifile` (main's new arguments and defaults).
- `solve_bootstrap` uses equilibrium 0, because `solve()` only solves that one in
  pulseopt.
- Docstrings were merged: both the `eq_idx` notes and main's `coord` notes are kept.

### `src/python/OpenFUSIONToolkit/TokaMaker/_interface.py`

Keeps both main's new bootstrap/kinetic bindings and pulseopt's `eq_idx`
signatures (`tokamaker_init_psi` etc.).

### `src/examples/TokaMaker/DIIID/DIIID_baseline_ex.ipynb`

The notebook merge driver (`git-nbmergedriver`) is not installed, so this was
resolved by hand. pulseopt's only source change was
`eval_NT_H_proxy(mygs._tMaker_equil[0], ...)`. Main's notebook was taken and
that one change re-applied; main's outputs are kept.

## Features restored (lost in earlier pulseopt merges)

pulseopt's merge of `main` (`b3c89bba0`) and later pulseopt commits dropped these
`TokaMaker` features, which existed at the merge base and still exist on main.
They look like accidental losses during conflict resolution, since John had
re-added similar ones by hand (eg. `05376d243` "Add _fe_ptr back into TokaMaker").
All are restored with `eq_idx` support:

- `TokaMaker.get_nodal_field(field_name, eq_idx=0)`
- `TokaMaker.calc_local_shear(eq_idx=0)`
- `TokaMaker.get_fsa(psi, psi_pad, npsi, eq_idx=0)`
- `TokaMaker.trace_surf(psi, nresample=None, eq_idx=0)`, restoring `nresample`
- `self._fe_ptr = c_void_p()` in `TokaMaker.reset()`

## Leftover single-equilibrium references fixed

Since `_tMaker_equil` is now a list, these places would raise `AttributeError`.
Some came from main's new code and some were already broken on pulseopt:

- `_core.py`: `set_psi_constraints(None)`, `set_mirnov_constraints(None)`,
  `get_targets` (now takes `eq_idx=0`), `plot_eddy` (now takes `eq_idx=0`), and the
  `compute_flux_integral` empty check (was `is None`, which is never true for a list).
- `mug_tok.py`: `MUGToksim` uses equilibrium 0.
- Tests from main: `test_TokaMaker_bootstrap_internal.py` and `test_TokaMaker_sawtooth.py`
  now use `mygs._tMaker_equil[0]`.
- `examples/TokaMaker/AdvancedWorkflows/NT_Ballooning_GPEC/DIIID_NT_ballooning_GPEC_ex.ipynb`.

Other non-conflicting changes from main (eg. `ITER_mesh.h5` in the TORAX example
becoming a symlink) are taken as is.

## Verification

- **Build:** scratch build of the merged source with gfortran-16, OpenMP, no MPI,
  using the external libraries from `builds/GCC/MPI`. It compiles with no errors
  and no warnings in `grad_shaf.F90` or `tokamaker_f.F90`.
- **Tests:** `physics/TokaMaker`: **143 passed, 1 skipped**. This needed `tqdm` and
  `cvxopt` on `PYTHONPATH` (see the first known issue below). Other test
  directories were not run.
- **Lint:** `generate_stack.py -l` is clean. `ruff check` reports 2 errors, both in
  pulseopt's `pulse_opt.py`, which this merge does not change: an unused `csv`
  import and E702 (two statements on one line, line 181).
- **Not tested:** the multi-equilibrium `multistep()` / `optimize_trajectories`
  workflow (`DIIID_pulse_opt.ipynb`), and MPI builds.

## Known issues from pulseopt (not addressed in this merge)

These predate the merge. They are listed here so they can be fixed in pulseopt itself:

1. **New hard Python dependencies.** `TokaMaker/__init__.py` imports
   `pulse_opt`, which imports `tqdm` and `cvxopt` at module level. Any
   `from OpenFUSIONToolkit.TokaMaker import ...` fails without them, so CI and
   users without them will break. Possible fixes: import lazily inside
   `optimize_trajectories`, or add them as optional dependencies.
2. **Solver lifecycle.** `tokamaker_init_psi` calls `gs_solvers(eq_idx)%setup`, and
   `gs_solve` calls `setup` again, which reallocates every work vector (leak).
   `gs_solve` calls `delete` at the end and `tokamaker_destroy` calls `delete`
   again (possible double free / crash on reset). The `oft_gs_solver` pointer
   members are not initialized to `NULL()`, so `ASSOCIATED` guards would not
   help as things stand.
3. **Step errors ignored without `ierr`.** In `gs_solve`, a failed `gs_step` only
   stops the loop when `ierr` is present. Otherwise iteration goes on with a bad
   state until `maxits`.
4. **`tokamaker_multistep` interop.** `sim_converged` is declared `LOGICAL`, but
   Python passes a `c_bool` pointer (`LOGICAL(c_bool)` is needed). `converged` in
   `gs_step` is `OPTIONAL` but assigned without a `PRESENT` check.
5. **Output.** `gs_solve` prints the per-iteration line even when `oft_env%pm` is
   false.
6. **ruff** errors in `pulse_opt.py` (see Verification).
