import shutil
import tempfile
from pathlib import Path
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
import traceback
from itertools import product
import numpy as np

ARCHIVE_NAME = "blackhawk_v3.0"
ARCHIVE = Path(ARCHIVE_NAME+".tar.bz2").resolve()

EXECUTABLE = Path("BlackHawk_tot.x").resolve()
TABLES = Path("fM_tables").resolve()
OUT = Path("results").resolve()

masses = np.logspace(13, 19, (19-13)*20+1, dtype=float)
#masses = [1e13, 1e14, 1e15, 2e15, 4e15] 
spins = [0., 0.5, 0.9, 0.9999]
scalar_masses = [5, 10, 30, 50]
jobs = [(M, a, m_DM) for (M,a, m_DM) in product(masses, spins, [None, *scalar_masses])]

Job = tuple[float, float, int|None]

KEEP = ["nu_e_secondary_spectrum.txt", "nu_mu_secondary_spectrum.txt", "dts.txt",
        "nu_tau_secondary_spectrum.txt", "neutrinos_primary_spectrum.txt", "life_evolutions.txt", "BH_spectrum.txt"]
DM_FILES = ["DM_primary_spectrum.txt"]

def pretty_sci_notation(x: float) -> str:
    return f"{x:.4g}".replace("+", "") # 1.10e+16 -> 1.1e16

def run_name(M: float, a: float, m_DM: float | None = None) -> str:
    name = f"M{pretty_sci_notation(M)}a{a:g}"
    if m_DM is not None:
        name += f"mDM{m_DM}"
    return name

def update_params(M: float, a: float, m_DM: float|None, path: Path) -> None:
    params = {}
    for line in path.read_text().splitlines():
        line = line.partition("#")[0]
        key, eq, value = line.partition("=")
        if eq:
            params[key.strip()] = value.strip()

    updates = {
        "metric": "0",
        "Mmin": f"{M:.3e}",
        "Mmax": f"{M:.3e}",
        "amin": f"{a:.4f}",
        "amax": f"{a:.4f}",
        "Qmin": "0.",
        "Qmax": "0.",
        "E_number": "1500",
        "Emin": f"{1e-2 * 1.06e13 / M}", # Values taken from nuhawkhunter
        "Emax": f"{1e5 * 1.06e13 / M}", # Values taken from nuhawkhunter
        "grav": "0",
        "destination_folder": run_name(M, a, m_DM),
    }
    
    if m_DM is not None:
        updates |= { # | operator merges dictionaries
            "add_DM": "1",
            "m_DM": f"{m_DM / 1e3}",
            "spin_DM": "0.",
            "dof_DM": "1",
        }

    if missing := updates.keys() - params.keys():
        raise KeyError(f"Keys not found in template: {sorted(missing)}")

    params.update(updates)
        
    path.write_text("".join(f"{k} = {v}\n" for k, v in params.items()))

def run_one(M: float, a: float, m_DM: float | None, blackhawkdir: Path) -> Path:
    name = run_name(M, a, m_DM)
    print(f"start {name}", flush=True)
    dest = OUT/name
    dest.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / ARCHIVE_NAME
        shutil.copytree(blackhawkdir, work)
        if m_DM is not None:
            for fg in ("f", "g"):
                shutil.copy( TABLES/f"{fg}_add0_m{m_DM}_nograv.txt", work/"src"/"tables"/f"fM_tables/{fg}M_add0_nograv.txt")
        shutil.copy(EXECUTABLE, work)
        
        update_params(M, a, m_DM, work / "parameters.txt")

        try:
            with open(dest / "run_blackhawk.log", "w") as log:
                subprocess.run([
                    f"./{EXECUTABLE.name}", "parameters.txt"],
                    cwd=work,
                    input="y\ny\n",
                    text=True,
                    check=True,
                    stdout=log,
                    stderr=subprocess.STDOUT
                )
        except subprocess.CalledProcessError as exc:
            if exc.returncode != 1:
                raise RuntimeError(f"BlackHawk failed with exit code {exc.returncode}, see {dest / 'run_blackhawk.log'}") from exc

        files = KEEP + (DM_FILES if m_DM is not None else []) + [name+".txt"]
        try:
            for f in files:
                shutil.copy(work/"results"/name/f, dest/f)
        except FileNotFoundError as exc:
            run_dir = work/"results"/name
            present = sorted(p.name for p in run_dir.iterdir()) if run_dir.is_dir() else "folder missing"
            raise FileNotFoundError(f"{exc.filename} not found; {run_dir.name} contains: {present}") from exc
#        shutil.copytree(work/"results", dest, dirs_exist_ok=True)
        return dest

def run_many(jobs: list[Job], max_workers: int=16) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        shutil.unpack_archive(ARCHIVE, tmp)
        blackhawkdir = Path(tmp) / ARCHIVE_NAME

        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = {pool.submit(run_one, *job, blackhawkdir=blackhawkdir): job for job in jobs}
            for future in as_completed(futures):
                job = futures[future]
                try:
                    print(f"done {job}: {future.result()}")
                except Exception as exc:
                    print(f"failed {job}: {exc!r}\n{traceback.format_exc()}", flush=True)


if __name__ == "__main__":
    run_many(jobs)




