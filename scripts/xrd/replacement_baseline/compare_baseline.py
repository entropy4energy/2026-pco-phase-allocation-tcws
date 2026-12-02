"""Independent screening fit of the archived P1 cells and two Cu lines."""
from pathlib import Path
import csv
from argparse import ArgumentParser
import itertools
import re

import numpy as np
# Neutral-atom Cromer–Mann coefficients. TOPAS uses ionic site labels.
FORM = {
    'Fe': ([11.7695, 7.3573, 3.5222, 2.3045],
           [4.7611, 0.3072, 15.3535, 76.8805], 1.0369),
    'O': ([3.0485, 2.2868, 1.5463, 0.8670],
          [13.2771, 5.7011, 0.3239, 32.9089], 0.2508),
}


def read_numeric(path, columns=2):
    rows = []
    with path.open(encoding='utf-8-sig', errors='replace', newline='') as f:
        for row in csv.reader(f):
            if len(row) < columns:
                continue
            try:
                values = [float(v) for v in row[:columns]]
            except ValueError:
                continue
            if 10 <= values[0] <= 80:
                rows.append(values)
    return np.asarray(rows)


def phases(path):
    model = path.read_text(encoding='cp1252')
    baseline = re.split(r'^xdd ', model, flags=re.M)[3]
    assert 'ADDH2__PCO_exported.raw' in baseline
    result = []
    for block in re.split(r'(?m)^\s*str\s*$', baseline)[1:]:
        name = re.search(r'phase_name "([^"]+)"', block)[1]
        mass, volume, fraction = map(float, re.search(
            r'MVW\(\s*([\d.]+),\s*([\d.]+),\s*([\d.]+)', block).groups())
        lattice = float(re.search(r'(?m)^\s*a\s+\S+\s+([\d.]+)', block)[1])
        sites = re.findall(r'site\s+\S+\s+num_posns\s+1\s+x\s+([\d.]+)\s+y\s+'
                           r'([\d.]+)\s+z\s+([\d.]+)\s+occ\s+(Fe|O)\S*\s+([\d.]+)'
                           r'\s+beq\s+([\d.]+)', block)
        hkl = np.asarray(list(itertools.product(range(-9, 10), repeat=3)))
        shells = (hkl**2).sum(axis=1)
        keep = (shells > 0) & (shells < (2*lattice*np.sin(np.deg2rad(41))/1.540596)**2)
        hkl, shells = hkl[keep], shells[keep]
        freqs = np.sqrt(shells)/(2*lattice)
        signal = np.zeros(len(hkl), complex)
        for species, (coeff, decay, offset) in FORM.items():
            atoms = [s for s in sites if s[3] == species]
            coords = np.array([s[:3] for s in atoms], float)
            occ = np.array([s[4] for s in atoms], float)
            beq = np.array([s[5] for s in atoms], float)
            f = np.exp(-freqs[:, None]**2*np.asarray(decay)) @ coeff + offset
            wave = np.exp(2j*np.pi*hkl@coords.T)
            signal += f*np.sum(wave*occ*np.exp(-freqs[:,None]**2*beq),axis=1)
        intensity = np.bincount(shells, np.abs(signal)**2)
        k = np.flatnonzero(intensity > intensity.max()*1e-7)
        result.append((name, lattice, mass, volume, fraction, np.sqrt(k), intensity[k]))
    assert [p[0] for p in result] in (['spinel_model', 'FeO'], ['Fe3O4', 'FeO'])
    return result


def profile(x, phase, lattice, zero, width, broad, eta):
    theta_offset = np.zeros(len(x))
    for wavelength, weight in ((1.540596, .653817), (1.544493, .346183)):
        theta = np.arcsin(wavelength*phase[5]/(2*lattice))
        centers = 2*np.rad2deg(theta)+zero
        intensity = (weight*phase[6]*(1+np.cos(2*theta)**2)/
                     (np.sin(theta)**2*np.cos(theta)))
        for center, amp, tangent in zip(centers, intensity, np.tan(theta)):
            fwhm = np.hypot(width, broad*tangent)
            i,j = x.searchsorted([center-max(2.5,12*fwhm),
                                  center+max(2.5,12*fwhm)])
            t = 2*(x[i:j]-center)/fwhm
            g = np.sqrt(4*np.log(2)/np.pi)*np.exp(-np.log(2)*t*t)/fwhm
            l = 2/np.pi/(1+t*t)/fwhm
            theta_offset[i:j] += amp*((1-eta)*g + eta*l)
    return theta_offset


def rwp(y, calc):
    return float(100*np.sqrt(np.sum((calc-y)**2/y)/np.sum(y)))


def fit(x, y, cells, order, shape, start=None, fixed_spinel=False):
    bg = np.polynomial.chebyshev.chebvander((x-x.mean())/(np.ptp(x)/2),order)
    weight = 1/np.sqrt(y)
    p0 = np.array([cells[0][1],cells[1][1],0,.11,.10,.08,.10,.45,.45])
    p = np.array(start if start is not None else p0)
    lower = [8.30,4.15,-.18,.025,0,.025,0,0,0]
    upper = [8.46,4.28,.18,.55,1,.55,1,1,1]
    step = np.array([.004,.002,.025,.04,.055,.04,.055,.15,.15])
    if fixed_spinel:
        p[0] = cells[0][1]
        step[0] = 0
    if shape == 'gaussian':
        p[-2:] = 0
        step[-2:] = 0

    def evaluate(q):
        a, b, z, w1, b1, w2, b2, e1, e2 = q
        profiles = [profile(x,cells[0],a,z,w1,b1,e1),
                    profile(x,cells[1],b,z,w2,b2,e2)]
        scale = np.array([max(prof.max(),1) for prof in profiles])
        mat = np.column_stack((bg,profiles[0]/scale[0], profiles[1]/scale[1]))
        weighted = mat*weight[:,None]
        coeff = np.linalg.lstsq(weighted, y*weight, rcond=None)[0]
        pred = mat @ coeff
        coeff_phase = coeff[-2:]/scale
        score = rwp(y,pred) if np.all(coeff_phase>0) else 1e3
        return score,pred,coeff_phase,bg @ coeff[:-2]

    best = evaluate(p)
    for shrink in (1,.5,.25,.125,.0625):
        for _ in range(12):
            improved = False
            for i, h in enumerate(step*shrink):
                if h == 0:
                    continue
                for direction in (-1,1):
                    trial = p.copy()
                    trial[i] = np.clip(p[i]+direction*h,lower[i],upper[i])
                    if trial[i] == p[i]:
                        continue
                    outcome = evaluate(trial)
                    if outcome[0] < best[0]-1e-7:
                        p,best = trial,outcome
                        improved = True
            if not improved:
                break
    a,b,z,w1,b1,w2,b2,e1,e2=p
    # Use the archived cell masses and cubic volumes for the scale-to-mass conversion.
    amounts = best[2]*np.asarray([cells[0][2]*a**3,cells[1][2]*b**3])
    return dict(spinel_wt_pct=100*amounts[0]/sum(amounts),
                spinel_a_angstrom=a,rocksalt_a_angstrom=b,zero_deg=z,
                spinel_fwhm_deg_35=np.hypot(w1,b1*np.tan(np.deg2rad(17.5))),
                rocksalt_fwhm_deg_43=np.hypot(w2,b2*np.tan(np.deg2rad(21.5))),
                rwp_pct=best[0], peak_signal_residual_pct=float(100*np.linalg.norm((y-best[1])*weight)/np.linalg.norm((y-best[3])*weight))),best[1],p


def main(data, output, check_inputs):
    ref = read_numeric(data / 'pco_baseline.csv')
    new = read_numeric(data / 'replacement_baseline/replacement_baseline_pattern.csv')
    export = read_numeric(data / 'rietveld_refinement/pco_baseline_exported.txt', 3)
    assert len(ref)==len(new)==len(export)==4189
    assert np.allclose(ref[:,0],new[:,0],atol=1e-7,rtol=0)
    print('Archive export matches original measured counts:',np.array_equal(ref[:,1],export[:,1]))
    archived_rwp = rwp(export[:,1], export[:,2])
    print('Archived TOPAS export Rwp:',archived_rwp,flush=True)
    cells = phases(data / 'rietveld_refinement/four_phases_rr4.pro')
    if check_inputs:
        return
    output.mkdir(parents=True, exist_ok=True)
    rows, curves = [],{}
    # Benchmark conditions set before assessing the alternative fit.
    fraction_tolerance, rwp_ratio_limit = 2.0, 1.25
    for sample, arr in [('original',ref),('replacement',new)]:
        start=None
        for order, shape in [(5,'pseudo-Voigt'),(3,'pseudo-Voigt'),(5,'gaussian')]:
            vals, prediction, p = fit(*arr.T,cells,order,shape,start)
            if start is None: start=p
            row = dict(sample=sample,background_order=order,profile=shape,**vals)
            print(row,flush=True)
            rows.append(row)
            if order==5 and shape=='pseudo-Voigt': curves[sample]=prediction
    with (output / 'screening_fits.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)
    validation=[]
    vals, prediction, params = fit(*ref.T, cells, 5, 'pseudo-Voigt', fixed_spinel=True)
    validation.append(dict(sample='original', variant='fixed original spinel lattice', **vals))
    for offset in (-.10,.10):
        initial = [cells[0][1],cells[1][1],offset,.11,.10,.08,.10,.45,.45]
        vals, prediction, params = fit(*new.T,cells,5,'pseudo-Voigt',initial)
        validation.append(dict(sample='replacement',variant=f'offset start {offset:+.2f} deg',**vals))
    with (output / 'offset_and_lattice_checks.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(validation[0]))
        writer.writeheader()
        writer.writerows(validation)
    for check in validation:
        print(check,flush=True)
    primary=rows[0]
    print('Pass benchmark:', abs(primary['spinel_wt_pct']-cells[0][4]) <= fraction_tolerance and
          primary['rwp_pct'] <= rwp_ratio_limit*archived_rwp,flush=True)

    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    plt.rcParams.update({'font.size':9, 'axes.spines.top':False,'axes.spines.right':False})
    fig, axes=plt.subplots(2,2,figsize=(9,5.7),layout='constrained')
    for ax,lim in zip(axes[0],[(10,80),(29,46)]):
        for name,arr,color in [('Original',ref,'#214b73'),('Replacement',new,'#a95025')]:
            ax.plot(arr[:,0],arr[:,1]/arr[:,1].max(),lw=.85,label=name,color=color)
        ax.set(xlim=lim,xlabel=r'$2\theta$ (degrees)',ylabel='Intensity / scan maximum')
    axes[0,0].legend(frameon=False)
    for ax, label in zip(axes.flat, 'abcd'):
        ax.text(.02,.97,f'({label})',transform=ax.transAxes,ha='left',va='top',weight='bold')
    for phase,lattice,zero,key,shells,color in (
        (cells[0],rows[0]['spinel_a_angstrom'],rows[0]['zero_deg'],'S',(8,11,16),'#465268'),
        (cells[1],rows[0]['rocksalt_a_angstrom'],rows[0]['zero_deg'],'R',(3,4),'#665539'),
    ):
        for shell in shells:
            assert any(abs(phase[5]**2-shell)<1e-6)
            x0=2*np.rad2deg(np.arcsin(1.540596*np.sqrt(shell)/(2*lattice)))+zero
            axes[0,1].axvline(x0,ymin=.02,ymax=.085,c=color,lw=.8)
            axes[0,1].text(x0,.102,key,c=color,transform=axes[0,1].get_xaxis_transform(),
                           ha='center',va='bottom',fontsize=8)
    for ax,(name,arr) in zip(axes[1],[('original',ref),('replacement',new)]):
        x,y=arr.T
        ax.plot(x,y,lw=.65,color='#222222',label='Observed')
        ax.plot(x,curves[name],lw=.75,color='#b65b37',label='Independent fit')
        ax.plot(x,y-curves[name],lw=.6,color='#506680',label='Residual')
        if name=='original':
            ax.plot(export[:,0],export[:,2],lw=.65,color='#21866d',label='Archived TOPAS')
        ax.set(title=name.capitalize(),xlabel=r'$2\theta$ (degrees)',ylabel='Intensity (counts)',xlim=(10,80))
        ax.legend(frameon=False,fontsize=7)
    fig.savefig(output / 'baseline_diffraction_comparison.pdf')
    fig.savefig(output / 'baseline_diffraction_comparison.png',dpi=180)


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', required=True, type=Path)
    parser.add_argument('--output-dir', required=True, type=Path)
    parser.add_argument('--check-inputs', action='store_true')
    args = parser.parse_args()
    main(args.data_dir, args.output_dir, args.check_inputs)
