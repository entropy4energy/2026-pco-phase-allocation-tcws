#!/usr/bin/env python3
from __future__ import annotations

import argparse
import math
import re
from pathlib import Path
from textwrap import dedent, wrap

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

COMPONENTS = ["Fe", "Mg", "Co", "Ni"]
PHASES = ["HALITE", "SPINEL"]
EXP_H2 = {
    (0.125, 800): 36.3,
    (0.250, 800): 96.5,
    (0.375, 800): 196.1,
    (0.125, 1100): 61.6,
    (0.250, 1100): 120.6,
    (0.375, 1100): 190.5,
}

LAMBDA_COEFS = {
    800: {"a": 1.0719018256, "b": -1.8985320590},
    1100: {"a": 0.9064498670, "b": -1.5780365254},
}


def parse_args():
    p = argparse.ArgumentParser(description="Process Task D PRSA model stages D5-D7.")
    p.add_argument("--c2", default="/mnt/data/c2_13x_packet_definitions.xlsx")
    p.add_argument("--d1", default="/mnt/data/taskd_d1_local_equilibrium_reduction_13x_output.xlsx")
    p.add_argument("--d2", default="/mnt/data/taskd_d2_halite_reduced_endmember_13x_output.xlsx")
    p.add_argument("--steam800", default="/mnt/data/taskd_d4_steam_800c_13x_output.xlsx")
    p.add_argument("--steam1100", default="/mnt/data/taskd_d4_steam_1100c_13x_output.xlsx")
    p.add_argument("--main-logpH2", type=float, default=-5.0)
    p.add_argument("--outdir", default="/mnt/data")
    return p.parse_args()


def x_from_token(token: str) -> float:
    m = re.search(r"x(\d{4})", token)
    if not m:
        raise ValueError(f"Cannot parse x token from {token}")
    return int(m.group(1))/1000.0


def x_token(x: float) -> str:
    return f"x{int(round(x*1000)):04d}"


def phase_from_sheet(sheet: str) -> str:
    if "HALITE" in sheet.upper():
        return "HALITE"
    if "SPINEL" in sheet.upper():
        return "SPINEL"
    return "SPINEL"  # D2 sheet names are x#### for SPINEL endmembers


def qtable_get(df: pd.DataFrame, quantity: str, unit: str | None = None) -> float:
    qcol = df.columns[0]
    vcol = df.columns[1]
    ucol = df.columns[2] if len(df.columns) > 2 else None
    mask = df[qcol].astype(str).str.strip().eq(quantity)
    if unit is not None and ucol is not None:
        mask = mask & df[ucol].astype(str).str.strip().eq(unit)
    vals = pd.to_numeric(df.loc[mask, vcol], errors="coerce").dropna()
    if len(vals) == 0:
        return 0.0
    return float(vals.iloc[0])


def parse_single_equilibrium_sheet(df: pd.DataFrame, x: float, packet_source_phase: str, source_sheet: str, state: str, model: str, z_lookup: dict) -> dict:
    rec = {
        "xFe": x,
        "x_token": x_token(x),
        "packet_id": f"{x_token(x)}_{packet_source_phase}",
        "source_phase": packet_source_phase,
        "state": state,
        "model": model,
        "source_sheet": source_sheet,
    }
    rec["temperature_C"] = qtable_get(df, "Temperature", "[°C]")
    rec["pressure_bar"] = qtable_get(df, "Pressure", "[bar]")
    rec["AC_O2"] = qtable_get(df, "Activity of O2 referred to the phase GAS", None)
    rec["FUG_O2_bar_calc"] = rec["AC_O2"] * rec["pressure_bar"] if rec["pressure_bar"] else np.nan
    nO = 0.0
    mass = 0.0
    for phase in ["HALITE", "SPINEL"]:
        rec[f"mass_{phase}_g"] = qtable_get(df, f"Amount of {phase}", "[g]")
        rec[f"nO_{phase}_mol"] = qtable_get(df, f"Amount of O in {phase}", "[mol]")
        nO += rec[f"nO_{phase}_mol"]
        mass += rec[f"mass_{phase}_g"]
        for comp in COMPONENTS:
            rec[f"n{comp}_{phase}_mol"] = qtable_get(df, f"Amount of {comp} in {phase}", "[mol]")
    for comp in COMPONENTS:
        rec[f"n{comp}_GAS_mol"] = qtable_get(df, f"Amount of {comp} in GAS", "[mol]")
    rec["nO_condensed_mol_per_mol_cations"] = nO
    rec["mass_condensed_g_per_mol_cations"] = mass
    # cation balance
    packet_key = rec["packet_id"]
    z = z_lookup.get(packet_key, {})
    max_abs_err = 0.0
    for comp in COMPONENTS:
        recovered = sum(rec.get(f"n{comp}_{phase}_mol", 0.0) for phase in PHASES) + rec.get(f"n{comp}_GAS_mol", 0.0)
        rec[f"n{comp}_recovered_mol"] = recovered
        rec[f"N_{comp}_input"] = z.get(f"z{comp}", np.nan)
        err = recovered - rec[f"N_{comp}_input"] if not math.isnan(rec[f"N_{comp}_input"]) else np.nan
        rec[f"balance_error_{comp}_mol"] = err
        if not math.isnan(err):
            max_abs_err = max(max_abs_err, abs(err))
    rec["cation_balance_max_abs_error_mol"] = max_abs_err
    rec["cation_balance_status"] = "PASS" if max_abs_err < 1e-4 else "FAIL"
    return rec


def parse_d1(path: str, z_lookup: dict) -> pd.DataFrame:
    xl = pd.ExcelFile(path)
    rows=[]
    for sh in xl.sheet_names:
        x=x_from_token(sh)
        phase=phase_from_sheet(sh)
        df=pd.read_excel(path, sheet_name=sh)
        rows.append(parse_single_equilibrium_sheet(df,x,phase,sh,"RED1300","D1_PCLE",z_lookup))
    return pd.DataFrame(rows)


def parse_d2(path: str, z_lookup: dict) -> pd.DataFrame:
    xl = pd.ExcelFile(path)
    rows=[]
    for sh in xl.sheet_names:
        x=x_from_token(sh)
        df=pd.read_excel(path, sheet_name=sh)
        # D2 is C5-like endmember for SPINEL packet
        rows.append(parse_single_equilibrium_sheet(df,x,"SPINEL",sh,"RED1300_HALITE_ENDMEMBER","D2_HALITE",z_lookup))
    return pd.DataFrame(rows)


def parse_steam(path: str, T: int, z_lookup: dict) -> pd.DataFrame:
    xl = pd.ExcelFile(path)
    rows=[]
    for sh in xl.sheet_names:
        df=pd.read_excel(path, sheet_name=sh)
        x=x_from_token(sh)
        phase=phase_from_sheet(sh)
        packet_id=f"{x_token(x)}_{phase}"
        z=z_lookup.get(packet_id,{})
        # locate columns
        ac_h2_cols=[c for c in df.columns if "Activity of H2 referred" in str(c)]
        ac_h2o_cols=[c for c in df.columns if "Activity of H2O" in str(c)]
        temp_cols=[c for c in df.columns if str(c).startswith("Temperature")]
        pres_cols=[c for c in df.columns if str(c).startswith("Pressure")]
        if not ac_h2_cols:
            raise ValueError(f"No H2 activity column in {sh}")
        ac_h2_col=ac_h2_cols[0]
        ac_h2o_col=ac_h2o_cols[0] if ac_h2o_cols else None
        temp_col=temp_cols[0] if temp_cols else None
        pres_col=pres_cols[0] if pres_cols else None
        for _,r in df.iterrows():
            ac_h2=float(pd.to_numeric(r.get(ac_h2_col), errors="coerce"))
            if not np.isfinite(ac_h2):
                continue
            pbar=float(pd.to_numeric(r.get(pres_col), errors="coerce")) if pres_col else 0.1
            if not np.isfinite(pbar) or pbar == 0:
                pbar=0.1
            temp=float(pd.to_numeric(r.get(temp_col), errors="coerce")) if temp_col else float(T)
            if not np.isfinite(temp):
                temp=float(T)
            ac_h2o=float(pd.to_numeric(r.get(ac_h2o_col), errors="coerce")) if ac_h2o_col else 0.4
            if not np.isfinite(ac_h2o):
                ac_h2o=0.4
            nO=0.0; mass=0.0
            rec={"xFe":x,"x_token":x_token(x),"packet_id":packet_id,"source_phase":phase,"TWS_C":T,"temperature_C":temp,"pressure_bar":pbar,"AC_H2":ac_h2,"AC_H2O":ac_h2o,"pH2_bar":ac_h2*pbar,"log10_pH2_bar":np.log10(ac_h2*pbar),"pH2O_bar":ac_h2o*pbar,"source_sheet":sh}
            for ph in PHASES:
                for typ,unit,label in [("Amount of", "[g]", "mass"),("Amount of O in", "[mol]", "nO")]:
                    col=f"{typ} {ph} {unit}"
                    val=float(pd.to_numeric(r.get(col,0.0), errors="coerce")) if col in df.columns else 0.0
                    if not np.isfinite(val): val=0.0
                    rec[f"{label}_{ph}_{'g' if unit=='[g]' else 'mol'}"]=val
                nO += rec.get(f"nO_{ph}_mol",0.0)
                mass += rec.get(f"mass_{ph}_g",0.0)
                for comp in COMPONENTS:
                    col=f"Amount of {comp} in {ph} [mol]"
                    val=float(pd.to_numeric(r.get(col,0.0), errors="coerce")) if col in df.columns else 0.0
                    if not np.isfinite(val): val=0.0
                    rec[f"n{comp}_{ph}_mol"]=val
            # gas cations may not be present in steam outputs; set 0 if absent
            for comp in COMPONENTS:
                gas_col=f"Amount of {comp} in GAS [mol]"
                val=float(pd.to_numeric(r.get(gas_col,0.0), errors="coerce")) if gas_col in df.columns else 0.0
                if not np.isfinite(val): val=0.0
                rec[f"n{comp}_GAS_mol"]=val
            rec["nO_steam_mol_per_mol_cations"]=nO
            rec["mass_condensed_g_per_mol_cations"]=mass
            rec["FUG_H2_bar_calc"]=rec["pH2_bar"]
            rec["FUG_H2O_bar_calc"]=rec["pH2O_bar"]
            max_abs_err=0.0
            for comp in COMPONENTS:
                recovered=sum(rec.get(f"n{comp}_{ph}_mol",0.0) for ph in PHASES)+rec.get(f"n{comp}_GAS_mol",0.0)
                rec[f"n{comp}_recovered_mol"]=recovered
                rec[f"N_{comp}_input"]=z.get(f"z{comp}",np.nan)
                err=recovered-rec[f"N_{comp}_input"] if not math.isnan(rec[f"N_{comp}_input"]) else np.nan
                rec[f"balance_error_{comp}_mol"]=err
                if not math.isnan(err): max_abs_err=max(max_abs_err,abs(err))
            rec["cation_balance_max_abs_error_mol"]=max_abs_err
            rec["cation_balance_status"]="PASS" if max_abs_err < 1e-4 else "FAIL"
            rows.append(rec)
    return pd.DataFrame(rows)


def make_report_pdf(text: str, formulas: list[tuple[str,str]], out_pdf: str, title: str):
    # Chunk text and formula blocks into pages. Simple but robust.
    with PdfPages(out_pdf) as pdf:
        # intro text pages
        lines=[]
        for para in text.split('\n'):
            if para.strip()=="":
                lines.append("")
            else:
                lines.extend(wrap(para, width=95, replace_whitespace=False))
        pages=[]; chunk=[]
        for ln in lines:
            chunk.append(ln)
            if len(chunk)>=45:
                pages.append(chunk); chunk=[]
        if chunk: pages.append(chunk)
        for i,pg in enumerate(pages,1):
            fig=plt.figure(figsize=(8.27,11.69)); plt.axis('off')
            fig.text(0.5,0.97, title if i==1 else title+" (continued)", ha='center', va='top', fontsize=14, fontweight='bold')
            fig.text(0.06,0.93,"\n".join(pg), ha='left', va='top', fontsize=9.2, family='DejaVu Sans')
            pdf.savefig(fig,bbox_inches='tight'); plt.close(fig)
        # formula pages
        per_page=4
        for start in range(0,len(formulas),per_page):
            fig=plt.figure(figsize=(8.27,11.69)); plt.axis('off')
            fig.text(0.5,0.97,"Formula reference: LaTeX source and rendered equations",ha='center',va='top',fontsize=14,fontweight='bold')
            y=0.91
            for label, latex in formulas[start:start+per_page]:
                fig.text(0.06,y,label,ha='left',va='top',fontsize=10,fontweight='bold')
                y-=0.035
                fig.text(0.06,y,"LaTeX: "+latex,ha='left',va='top',fontsize=8.5,family='monospace')
                y-=0.055
                fig.text(0.50,y,"$"+latex+"$",ha='center',va='top',fontsize=13)
                y-=0.14
            pdf.savefig(fig,bbox_inches='tight'); plt.close(fig)


def main():
    args=parse_args()
    outdir=Path(args.outdir); outdir.mkdir(parents=True,exist_ok=True)
    # C2 packet data
    packets=pd.read_excel(args.c2, sheet_name="Packet_Definitions")
    packets["x_token"] = packets["xFe"].apply(x_token)
    packets["packet_id_norm"] = packets["x_token"] + "_" + packets["source_phase"].astype(str).str.upper()
    # Use expected z column names
    z_lookup={}
    for _,r in packets.iterrows():
        z_lookup[r["packet_id_norm"]]={"zFe":float(r["zFe"]),"zMg":float(r["zMg"]),"zCo":float(r["zCo"]),"zNi":float(r["zNi"])}
    # reference mass and nO_A
    c2_summary=packets.groupby("xFe").agg(mref_g=("mass_A_g","sum"), nO_A_mol=("O_A_mol","sum"), total_ncat_A=("ncat_A_mol","sum"), num_packets=("packet_id","count")).reset_index()
    c2_summary["x_token"]=c2_summary["xFe"].apply(x_token)

    d1=parse_d1(args.d1, z_lookup)
    d2=parse_d2(args.d2, z_lookup)
    steam800=parse_steam(args.steam800,800,z_lookup)
    steam1100=parse_steam(args.steam1100,1100,z_lookup)
    steam=pd.concat([steam800,steam1100],ignore_index=True)

    # D3 effective reduction: create per x/T for H and S
    d1_simple=d1[["xFe","x_token","packet_id","source_phase","nO_condensed_mol_per_mol_cations","cation_balance_status","FUG_O2_bar_calc"]].rename(columns={"nO_condensed_mol_per_mol_cations":"nO_RED_PCLE"})
    d2_simple=d2[["xFe","x_token","packet_id","source_phase","nO_condensed_mol_per_mol_cations","cation_balance_status","FUG_O2_bar_calc"]].rename(columns={"nO_condensed_mol_per_mol_cations":"nO_RED_HALITE_ENDMEMBER"})
    # pivot d1 wide by source phase
    red_rows=[]
    for x, g in packets.groupby("xFe"):
        x_tok=x_token(x)
        row_base={"xFe":x,"x_token":x_tok}
        # get packet info
        for T in [800,1100]:
            rec=row_base.copy(); rec["TWS_C"]=T
            lam=LAMBDA_COEFS[T]["a"] + LAMBDA_COEFS[T]["b"]*x
            rec["lambda_R_raw"] = lam
            rec["lambda_R"] = min(1.0,max(0.0,lam))
            nO_red_eff=0.0; nO_red_pcle_total=0.0; nO_red_hal_end_total=0.0
            for _,p in g.iterrows():
                pid=p["packet_id_norm"]
                source=p["source_phase"].upper()
                ncat=float(p["ncat_A_mol"])
                d1row=d1_simple[d1_simple["packet_id"]==pid]
                if d1row.empty: raise ValueError(f"Missing D1 row for {pid}")
                nO_pcle=float(d1row.iloc[0]["nO_RED_PCLE"])
                if source=="SPINEL":
                    d2row=d2_simple[(d2_simple["xFe"].round(6)==round(x,6))]
                    if d2row.empty: raise ValueError(f"Missing D2 row for {pid}")
                    nO_hal=float(d2row.iloc[0]["nO_RED_HALITE_ENDMEMBER"])
                    nO_eff=(1-rec["lambda_R"])*nO_pcle + rec["lambda_R"]*nO_hal
                    rec["SPINEL_nO_RED_PCLE_per_cat"] = nO_pcle
                    rec["SPINEL_nO_RED_HALITE_per_cat"] = nO_hal
                    rec["SPINEL_nO_RED_eff_per_cat"] = nO_eff
                    rec["SPINEL_ncat_A_mol"] = ncat
                    nO_red_hal_end_total += ncat*nO_hal
                else:
                    nO_eff=nO_pcle
                    rec["HALITE_nO_RED_PCLE_per_cat"] = nO_pcle
                    rec["HALITE_nO_RED_eff_per_cat"] = nO_eff
                    rec["HALITE_ncat_A_mol"] = ncat
                    nO_red_hal_end_total += ncat*nO_pcle
                nO_red_pcle_total += ncat*nO_pcle
                nO_red_eff += ncat*nO_eff
            rec["nO_RED_PCLE_sample_mol"] = nO_red_pcle_total
            rec["nO_RED_HALITE_endmember_sample_mol"] = nO_red_hal_end_total
            rec["nO_RED_effective_sample_mol"] = nO_red_eff
            red_rows.append(rec)
    d3=pd.DataFrame(red_rows).merge(c2_summary[["xFe","mref_g","nO_A_mol"]],on="xFe",how="left")
    d3["Y_inventory_umol_g"] = (d3["nO_A_mol"] - d3["nO_RED_effective_sample_mol"])/d3["mref_g"]*1e6
    d3["Y_inventory_umol_g"] = d3["Y_inventory_umol_g"].clip(lower=0)

    # D4 steam sum and D5 inventory
    # Make canonical logpH2 grid rounding, filter duplicated? aggregate by x, packet, T, log rounded.
    steam["log10_pH2_round"] = steam["log10_pH2_bar"].round(6)
    # remove duplicates using mean
    steam_g = steam.groupby(["xFe","x_token","packet_id","source_phase","TWS_C","log10_pH2_round"], as_index=False).agg(
        log10_pH2_bar=("log10_pH2_bar","mean"),
        AC_H2=("AC_H2","mean"), pH2_bar=("pH2_bar","mean"),
        AC_H2O=("AC_H2O","mean"), pH2O_bar=("pH2O_bar","mean"),
        nO_steam_mol_per_mol_cations=("nO_steam_mol_per_mol_cations","mean"),
        mass_condensed_g_per_mol_cations=("mass_condensed_g_per_mol_cations","mean"),
        cation_balance_max_abs_error_mol=("cation_balance_max_abs_error_mol","max"),
    )
    steam_g["cation_balance_status"] = np.where(steam_g["cation_balance_max_abs_error_mol"]<1e-4,"PASS","FAIL")

    # join ncat and mref
    pkt_small=packets[["xFe","packet_id_norm","source_phase","ncat_A_mol"]].rename(columns={"packet_id_norm":"packet_id"})
    steam_join=steam_g.merge(pkt_small,on=["xFe","packet_id","source_phase"],how="left")
    steam_join["nO_steam_sample_contribution_mol"] = steam_join["ncat_A_mol"]*steam_join["nO_steam_mol_per_mol_cations"]
    # aggregate to sample by x/T/logpH2
    sample_steam=steam_join.groupby(["xFe","x_token","TWS_C","log10_pH2_round"],as_index=False).agg(
        log10_pH2_bar=("log10_pH2_bar","mean"), AC_H2=("AC_H2","mean"), pH2_bar=("pH2_bar","mean"), AC_H2O=("AC_H2O","mean"), pH2O_bar=("pH2O_bar","mean"),
        nO_steam_sample_mol=("nO_steam_sample_contribution_mol","sum"),
        steam_cation_balance_max_abs_error_mol=("cation_balance_max_abs_error_mol","max"),
    )
    d5=sample_steam.merge(d3[["xFe","TWS_C","mref_g","nO_A_mol","nO_RED_effective_sample_mol","Y_inventory_umol_g","lambda_R"]], on=["xFe","TWS_C"], how="left")
    d5["delta_nO_steam_mol"] = d5["nO_steam_sample_mol"] - d5["nO_RED_effective_sample_mol"]
    d5["Y_steam_eq_umol_g_raw"] = d5["delta_nO_steam_mol"] / d5["mref_g"] * 1e6
    d5["Y_steam_eq_umol_g"] = d5["Y_steam_eq_umol_g_raw"].clip(lower=0)
    d5["Y_infinity_umol_g"] = np.minimum(d5["Y_steam_eq_umol_g"], d5["Y_inventory_umol_g"]).clip(lower=0)

    # D6 anchors at main logpH2
    main= d5.iloc[(d5["log10_pH2_bar"]-args.main_logpH2).abs().argsort()].copy()
    # The above returns whole sorted globally; better filter nearest per x/T
    idx=d5.groupby(["xFe","TWS_C"])["log10_pH2_bar"].apply(lambda s: (s-args.main_logpH2).abs().idxmin()).values
    main=d5.loc[idx].copy().sort_values(["TWS_C","xFe"])
    main["main_logpH2_target"] = args.main_logpH2
    main["logpH2_error"] = main["log10_pH2_bar"] - args.main_logpH2
    # anchors
    anchors=[]
    for (x,T), exp in EXP_H2.items():
        row=main[(main["xFe"].round(6)==round(x,6)) & (main["TWS_C"]==T)]
        if row.empty:
            raise ValueError(f"Missing Yinf for anchor {x},{T}")
        yinf=float(row.iloc[0]["Y_infinity_umol_g"])
        anchors.append({"xFe":x,"TWS_C":T,"Y_exp_umol_g":exp,"Y_infinity_umol_g":yinf,"eta_anchor_raw":exp/yinf if yinf>0 else np.nan,"log10_pH2_bar_used":float(row.iloc[0]["log10_pH2_bar"])})
    eta_anchors=pd.DataFrame(anchors)
    # fit eta vs x for each T
    fits=[]; final_rows=[]
    for T,g in eta_anchors.groupby("TWS_C"):
        x=g["xFe"].to_numpy(); y=g["eta_anchor_raw"].to_numpy()
        b,a=np.polyfit(x,y,1) # y = b x + a
        fits.append({"TWS_C":T,"eta_intercept_a":a,"eta_slope_b":b,"formula":f"eta_{T}(x) = {a:.10f} + ({b:.10f}) x","method":"least-squares through three existing H2 anchors"})
        for _,r in main[main["TWS_C"]==T].iterrows():
            eta_raw=a+b*r["xFe"]
            eta_clip=min(1.0,max(0.0,eta_raw))
            yfinal=eta_clip*r["Y_infinity_umol_g"]
            final_rows.append({**r.to_dict(),"eta_fit_raw":eta_raw,"eta_fit_clipped":eta_clip,"Y_H2_final_umol_g":yfinal})
    eta_fits=pd.DataFrame(fits)
    final=pd.DataFrame(final_rows).sort_values(["xFe","TWS_C"])
    # experiment table
    exp_df=pd.DataFrame([{"xFe":x,"TWS_C":T,"Y_H2_exp_umol_g":v} for (x,T),v in EXP_H2.items()]).sort_values(["TWS_C","xFe"])
    # residuals at anchors
    anchor_res=final.merge(exp_df,on=["xFe","TWS_C"],how="inner")
    anchor_res["residual_model_minus_exp_umol_g"] = anchor_res["Y_H2_final_umol_g"] - anchor_res["Y_H2_exp_umol_g"]
    # QC
    qc=[]
    def add_qc(name,status,details): qc.append({"check":name,"status":status,"details":details})
    add_qc("D1 cation balance", "PASS" if (d1["cation_balance_status"]=="PASS").all() else "FAIL", f"{(d1['cation_balance_status']=='PASS').sum()}/{len(d1)} PASS")
    add_qc("D2 cation balance", "PASS" if (d2["cation_balance_status"]=="PASS").all() else "FAIL", f"{(d2['cation_balance_status']=='PASS').sum()}/{len(d2)} PASS")
    add_qc("D4 steam cation balance", "PASS" if (steam_g["cation_balance_status"]=="PASS").all() else "FAIL", f"{(steam_g['cation_balance_status']=='PASS').sum()}/{len(steam_g)} packet-pH2 rows PASS")
    add_qc("D1 O2 fugacity", "PASS" if np.nanmax(np.abs(d1["FUG_O2_bar_calc"]-1e-6))<1e-8 else "FAIL", f"max abs err = {np.nanmax(np.abs(d1['FUG_O2_bar_calc']-1e-6)):.3e} bar")
    add_qc("D2 O2 fugacity", "PASS" if np.nanmax(np.abs(d2["FUG_O2_bar_calc"]-1e-6))<1e-8 else "FAIL", f"max abs err = {np.nanmax(np.abs(d2['FUG_O2_bar_calc']-1e-6)):.3e} bar")
    add_qc("D2 endpoint ordering", "PASS" if all(d3["SPINEL_nO_RED_HALITE_per_cat"] < d3["SPINEL_nO_RED_PCLE_per_cat"]) else "FAIL", "SPINEL HALITE-endmember reduced oxygen must be below PCLE reduced oxygen")
    add_qc("Effective lambda bounds", "PASS" if ((d3["lambda_R"]>=0)&(d3["lambda_R"]<=1)).all() else "FAIL", f"lambda range {d3['lambda_R'].min():.3f} to {d3['lambda_R'].max():.3f}")
    add_qc("Y bounds", "PASS" if ((final["Y_H2_final_umol_g"]<=final["Y_infinity_umol_g"]+1e-8)&(final["Y_infinity_umol_g"]<=final["Y_inventory_umol_g"]+1e-8)).all() else "FAIL", "0 <= final <= Y_infinity <= Y_inventory")
    add_qc("Eta bounds", "PASS" if ((final["eta_fit_clipped"]>=0)&(final["eta_fit_clipped"]<=1)).all() else "FAIL", f"eta clipped range {final['eta_fit_clipped'].min():.3f} to {final['eta_fit_clipped'].max():.3f}")
    qc_df=pd.DataFrame(qc)
    # wide for origin
    wide=final.pivot(index="xFe",columns="TWS_C",values=["Y_H2_final_umol_g","Y_infinity_umol_g","eta_fit_clipped","Y_inventory_umol_g"]).reset_index()
    wide.columns=["xFe"]+[f"{a}_{b}C" for a,b in wide.columns[1:]]
    # attach experiment columns
    exp_wide=exp_df.pivot(index="xFe",columns="TWS_C",values="Y_H2_exp_umol_g").reset_index()
    exp_wide.columns=["xFe"]+[f"Experiment_{int(c)}C" for c in exp_wide.columns[1:]]
    wide=wide.merge(exp_wide,on="xFe",how="left")

    # Write workbook
    out_xlsx=outdir/"taskd_phase_resolved_source_allocation_13x_final_model.xlsx"
    with pd.ExcelWriter(out_xlsx, engine="xlsxwriter") as writer:
        pd.DataFrame({"Item":["Purpose","Main log10(pH2/bar)","Lambda source","Steam H2O condition","Reduction condition"],"Value":["Task D PRSA model stages D5-D7",args.main_logpH2,"Task C single-linear lambda, temperature-specific","AC(H2O1,GAS)=0.4 at P=0.1 bar -> pH2O=0.04 bar","AC(O2,GAS)=1E-5 at P=0.1 bar -> pO2=1E-6 bar"]}).to_excel(writer,sheet_name="Instructions",index=False)
        packets.to_excel(writer,sheet_name="D0_C2_Packets",index=False)
        d1.to_excel(writer,sheet_name="D1_PCLE_Reduction",index=False)
        d2.to_excel(writer,sheet_name="D2_HALITE_Endmember",index=False)
        d3.to_excel(writer,sheet_name="D3_Effective_Reduction",index=False)
        steam_g.to_excel(writer,sheet_name="D4_Steam_Equilibrium_Long",index=False)
        d5.to_excel(writer,sheet_name="D5_Thermo_Inventory_Long",index=False)
        main.to_excel(writer,sheet_name="D5_Main_pH2_Selected",index=False)
        eta_anchors.to_excel(writer,sheet_name="D6_Eta_Anchors",index=False)
        eta_fits.to_excel(writer,sheet_name="D6_Eta_Fits",index=False)
        final.to_excel(writer,sheet_name="D7_Final_13x",index=False)
        wide.to_excel(writer,sheet_name="Wide_For_Origin",index=False)
        exp_df.to_excel(writer,sheet_name="Experiment_Anchors",index=False)
        anchor_res.to_excel(writer,sheet_name="Anchor_Residuals",index=False)
        qc_df.to_excel(writer,sheet_name="QC",index=False)
        # formula reference
        formulas_df=pd.DataFrame({
            "Name":["lambda 800","lambda 1100","effective reduced oxygen","steam equilibrium capacity","inventory cap","finite-time yield"],
            "Formula":[
                r"lambda_{800}(x)=1.0719018256-1.8985320590x",
                r"lambda_{1100}(x)=0.9064498670-1.5780365254x",
                r"\bar n_{O,S}^{R,eff}=(1-\lambda_T)\bar n_{O,S}^{R,PCLE}+\lambda_T\bar n_{O,S}^{R,H}",
                r"Y_{steam}^{eq}=\frac{10^6}{m_{ref}}\sum_p n_{cat,p}^A\max(0,\bar n_{O,p}^{W,T}-\bar n_{O,p}^{R,eff})",
                r"Y_{\infty}=\max\left[0,\min\left(Y_{steam}^{eq},Y_{inventory}\right)\right]",
                r"Y_{H_2}^{60}=\eta_T(x)Y_{\infty}(x,T)",
            ]
        })
        formulas_df.to_excel(writer,sheet_name="Formula_Reference",index=False)
        # formatting
        wb=writer.book
        for sheet in writer.sheets.values():
            sheet.freeze_panes(1,0)
            sheet.set_zoom(90)
        for name in writer.sheets:
            ws=writer.sheets[name]
            ws.autofit()

  
    print(f"Saved workbook: {out_xlsx}")
    print(f"Saved report TXT: {out_txt}")
    print(f"Saved report PDF: {out_pdf}")

if __name__ == "__main__":
    main()
