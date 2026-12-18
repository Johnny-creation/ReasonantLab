"""Identify positive physical coefficients, without microphone or centre-hit fitting."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares
from scipy.stats import qmc
from resonantlab import bridgefit as b
from .bridgefit_source import DEVELOPMENT, OUT


def records():
    with np.load(OUT/"mobility.npz", allow_pickle=False) as file:
        return file["guitar"], file["Hz"], file["velocity_per_force"]


def driving(x):
    return x[..., [0,1], [0,2]]


def db(x):
    return 20.*np.log10(np.maximum(1.e-12,abs(x)))


def unit(x):
    return x/np.maximum(abs(x),1.e-12)


class Loss:
    """Robust fit of log-magnitude and phase, with a log-scale prior.

    For a group, use the mean of the input log magnitudes and the circular
    mean vector (retaining its length as the phase-consistency confidence).
    """
    def __init__(self, freq, target):
        self.model = b.Mobility(freq)
        self.weight = ((freq/200.)**(-.28))[:,None]
        self.amplitude = db(target).mean(0)
        self.direction = unit(target).mean(0)
        self.phase = 4.0
        self.penalty = .38*np.sqrt(len(freq)*2)
        self.last = None

    def calculate(self, x):
        if self.last is not None and np.array_equal(x,self.last):
            return self.residual,self.jacobian
        p = np.clip(np.exp(x),b.LOW,b.HIGH)
        y, J = self.model.evaluate(p,sensor_kg=.001,jac=True)
        v = driving(y)
        dv = J[:,[0,1],[0,2],:]*p/v[:,:,None]  # d log Y / d log p
        direct = unit(v)
        delta = (db(v)-self.amplitude)*self.weight
        phase = self.phase*(direct-self.direction)*self.weight
        jac_d = (20./np.log(10.))*dv.real*self.weight[:,:,None]
        jac_f = 1j*(self.phase*direct*self.weight)[:,:,None]*dv.imag
        self.residual = np.r_[delta.ravel(),phase.real.ravel(),phase.imag.ravel(),self.penalty*x]
        self.jacobian = np.vstack((jac_d.reshape(-1,len(p)),jac_f.real.reshape(-1,len(p)),
                                   jac_f.imag.reshape(-1,len(p)),self.penalty*np.eye(len(p))))
        self.last = x.copy()
        return self.residual,self.jacobian

    def score(self, p):
        # Fast ranking of starting points on the coarser grid.
        y = driving(self.model.evaluate(p,sensor_kg=.001))
        d = ((db(y)-self.amplitude)*self.weight)**2
        phase = abs((unit(y)-self.direction)*self.phase*self.weight)**2
        return np.mean(d+phase) + .38**2*np.sum(np.log(p)**2)

    def fit(self, p, iterations):
        fit = least_squares(lambda x:self.calculate(x)[0], np.log(p),
                            jac=lambda x:self.calculate(x)[1],
                            bounds=(np.log(b.LOW),np.log(b.HIGH)), method="trf",
                            loss="soft_l1", f_scale=3., max_nfev=iterations, ftol=2.e-7)
        return np.clip(np.exp(fit.x),b.LOW,b.HIGH),fit


def fit_pool(freq, target):
    sample = (freq<=1000) & ((freq-60)%10 == 0)
    coarse = Loss(freq[sample],target[:,sample])
    candidates = np.exp(qmc.scale(qmc.Sobol(len(b.FIELDS),seed=4193).random_base2(8),
                                  np.log(b.LOW),np.log(b.HIGH)))
    ranked = np.argsort([coarse.score(row) for row in candidates])[:5]
    sample = (freq<=1000) & ((freq<=300) | (freq%4==0))
    full = Loss(freq[sample],target[:,sample])
    fits = []
    for start in [b.BASE,*candidates[ranked]]:
        p,opt = full.fit(start,95)
        print("cost %.2f after %d steps"%(opt.cost,opt.nfev),np.round(p,3),flush=True)
        fits.append((opt.cost,p,opt))
    return min(fits,key=lambda item:item[0])


def run(population_only=False, reuse_population=False):
    ids, freq, y = records()
    dest = Path(b.__file__).with_suffix(".json")
    train = np.isin(ids,DEVELOPMENT)
    if reuse_population:
        pooled = b.parameters()
    else:
        cost,pooled,opt = fit_pool(freq,driving(y[train]))
        details = dict(soft_l1_cost=cost,nfev=opt.nfev,
                       log_jacobian_singular_values=np.linalg.svd(opt.jac,compute_uv=False).tolist())
        (OUT/"population_fit.json").write_text(json.dumps(details,indent=2)+"\n")
    profiles = {"pooled":pooled.tolist()}
    if not population_only:
        # Individual fits are a separate experiment. Evaluate only on distinct
        # input/output paths or frequency bins and never refit the population.
        sample = (freq<=1000) & ((freq<=300) | (freq%4==0))
        for g,row in zip(ids,y):
            loss = Loss(freq[sample],driving(row[sample])[None,...])
            p,fit = loss.fit(pooled,55)
            profiles[f"g{g:02d}"] = p.tolist()
            print(f"g{g:02d}",fit.nfev,round(fit.cost,2),flush=True)
    result = dict(fields=b.FIELDS,source=b.REFERENCE,
                  credit="Derived from Robert Mores (2021), CC BY 4.0, https://creativecommons.org/licenses/by/4.0/",
                  transformation="Positive physical coefficient estimates. No recorded audio or IR.",
                  pooled_development_ids=DEVELOPMENT,
                  training_mobility_sha256=hashlib.sha256((OUT/"mobility.npz").read_bytes()).hexdigest(),
                  profiles=profiles)
    dest.write_text(json.dumps(result,indent=2)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--population-only",action="store_true")
    parser.add_argument("--reuse-population",action="store_true")
    opts=parser.parse_args()
    run(opts.population_only,opts.reuse_population)
