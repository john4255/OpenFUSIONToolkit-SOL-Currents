#------------------------------------------------------------------------------
# Flexible Unstructured Simulation Infrastructure with Open Numerics (Open FUSION Toolkit)
#
# SPDX-License-Identifier: LGPL-3.0-only
#------------------------------------------------------------------------------
# TokaMaker tests: multistep() sessions end when the inputs their solvers were set up from change, and the model
# can be reset during a session
import pytest
from tokamaker_testing import mp_run, create_ITER_mesh, setup_ITER_gs, set_ITER_constraints
from OpenFUSIONToolkit import OFT_env
from OpenFUSIONToolkit.TokaMaker import TokaMaker
from OpenFUSIONToolkit.TokaMaker.meshing import load_gs_mesh
from OpenFUSIONToolkit._interface import oftpy_dump_cov

# Steps per session: the ITER case does not converge in this many steps from init_psi()
MAXITS = 3


def init_ITER_psi(mygs):
    mygs.init_psi(6.3,0.5,2.0,1.4,0.0)


def run_steps(mygs,nsteps):
    '''Call `multistep()` `nsteps` times, returning the error message of each call (`None` if no error)'''
    errors = []
    for _ in range(nsteps):
        try:
            mygs.multistep()
            errors.append(None)
        except ValueError as e:
            errors.append(str(e))
    return errors


def run_session_case(mp_q):
    create_ITER_mesh(1.0)
    mygs = setup_ITER_gs(OFT_env(nthreads=-1),2,maxits=MAXITS)
    set_ITER_constraints(mygs)
    results = {}
    # Each new session starts its step count again, so MAXITS more steps are allowed
    init_ITER_psi(mygs)
    run_steps(mygs,MAXITS-1)
    init_ITER_psi(mygs)
    results['init_psi'] = run_steps(mygs,MAXITS)
    init_ITER_psi(mygs)
    run_steps(mygs,MAXITS-1)
    mygs.replace_eq(source_eq=mygs.copy_eq())
    results['replace_eq'] = run_steps(mygs,MAXITS)
    # The solver allocates its time-dependent terms at setup
    init_ITER_psi(mygs)
    run_steps(mygs,1)
    mygs.set_psi_dt(mygs.get_psi(False),1.E-3)
    results['set_psi_dt'] = run_steps(mygs,1)
    mygs.set_psi_dt(mygs.get_psi(False),-1.0)
    # The solvers refer to the equilibria that reset() frees
    init_ITER_psi(mygs)
    run_steps(mygs,1)
    mygs.reset()
    results['reset'] = True
    mp_q.put(results)
    oftpy_dump_cov()


@pytest.mark.coverage
def test_multistep_sessions():
    '''A new session starts when an equilibrium is initialized or replaced or the time step changes, and reset()
    works during a session'''
    results = mp_run(run_session_case,(),timeout=180)
    assert results is not None, "FAILED: process died!"
    for name in ('init_psi','replace_eq','set_psi_dt'):
        assert results[name] == [None]*len(results[name]), name
    assert results['reset']


def run_before_setup_case(mp_q):
    create_ITER_mesh(1.0)
    mygs = TokaMaker(OFT_env(nthreads=-1))
    mesh_pts,mesh_lc,mesh_reg,coil_dict,cond_dict = load_gs_mesh('ITER_mesh.h5')
    mygs.setup_mesh(mesh_pts,mesh_lc,mesh_reg)
    mygs.setup_regions(cond_dict=cond_dict,coil_dict=coil_dict)
    errors = {}
    for name, call in (('solve',mygs.solve),('multistep',mygs.multistep)):
        try:
            call()
            errors[name] = None
        except ValueError as e:
            errors[name] = str(e)
    mp_q.put(errors)
    oftpy_dump_cov()


@pytest.mark.coverage
def test_solve_before_setup():
    '''Solving before the solver is set up raises an error'''
    errors = mp_run(run_before_setup_case,(),timeout=120)
    assert errors is not None, "FAILED: process died!"
    for name, error in errors.items():
        assert (error is not None) and ('Equilibrium object not allocated' in error), name
