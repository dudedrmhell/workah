cat << 'EOF' > precision_solver_v2.py
import itertools
import multiprocessing as mp
import time
import os
import sys
import signal
from bip_utils import (
    Bip39MnemonicValidator,
    Bip39SeedGenerator,
    Bip44,
    Bip44Coins,
    Bip44Changes
)

TARGET_ADDRESS = "0x635739254bde27d28301f25ad57c3cac3c3468f3".lower()
CHECKPOINT_FILE = "v2_checkpoint.txt"

# Jendela kandidat BIP-39 yang disinkronkan dengan visual grid kartesius
HOURS = [
    # Jam 1 (X: 1 s.d 4, Y: 5 s.d 9)
    ["movie", "negative", "nut", "nephew", "net", "next", "night", "noble"],
    # Jam 2 (X: 5 s.d 9, Y: 3 s.d 6)
    ["pill", "pilot", "possible", "problem", "polar", "pole", "pond", "portion"],
    # Jam 3 (X: 7 s.d 10, Y: -1 s.d 2)
    ["random", "retreat", "rocket", "ribbon", "ridge", "ring", "risk", "road"],
    # Jam 4 (X: 5 s.d 8, Y: -4 s.d -7) -> Sisi BLEACH/BEACH
    ["bleach", "beach", "strategy", "silver", "simple"],
    # Jam 5 (X: 2 s.d 5, Y: -7 s.d -10)
    ["south", "summer", "supreme", "suit", "sun", "sugar", "surround"],
    # Jam 6 (X: -2 s.d 2, Y: -8 s.d -10)
    ["tunnel", "turkey", "turn", "twelve", "tube", "twice", "twist"],
    # Jam 7 (X: -5 s.d -2, Y: -7 s.d -10)
    ["unique", "unit", "universe", "unfold", "unfair", "unknown"],
    # Jam 8 (X: -9 s.d -5, Y: -4 s.d -7)
    ["stick", "still", "solution", "solid", "solar", "soldier", "source"],
    # Jam 9 (X: -10 s.d -7, Y: -1 s.d 2) -> Sisi LOGIC
    ["logic", "recycle", "reflect", "rescue", "riot", "rich", "rifle"],
    # Jam 10 (X: -9 s.d -5, Y: 3 s.d 6)
    ["notable", "mosquito", "outside", "notice", "novel", "nurse"],
    # Jam 11 (X: -5 s.d -2, Y: 5 s.d 9)
    ["lizard", "major", "meadow", "matrix", "match", "matter"],
    # Jam 12 (X: -2 s.d 2, Y: 7 s.d 10) -> Sisi POWERFUL MOSS
    ["moss", "power", "lobster", "legend", "limit", "lion"]
]

validator = Bip39MnemonicValidator()

def check_phrase(words):
    mnemonic = " ".join(words)
    if not validator.IsValid(mnemonic):
        return None

    try:
        seed = Bip39SeedGenerator(mnemonic).Generate()
        ctx = Bip44.FromSeed(seed, Bip44Coins.ETHEREUM)
        
        # 1. Standard BIP-44 MetaMask Path (Account 0-2, Index 0-4)
        for acc in range(3):
            acc_ctx = ctx.Purpose().Coin().Account(acc).Change(Bip44Changes.CHAIN_EXT)
            for idx in range(5):
                addr = acc_ctx.AddressIndex(idx).PublicKey().ToAddress()
                if addr.lower() == TARGET_ADDRESS:
                    return (mnemonic, f"m/44'/60'/{acc}'/0/{idx}", addr)
                    
        # 2. Standard Ledger Path (m/44'/60'/0'/x)
        acc_direct = ctx.Purpose().Coin().Account(0)
        for idx in range(5):
            addr = acc_direct.AddressIndex(idx).PublicKey().ToAddress()
            if addr.lower() == TARGET_ADDRESS:
                return (mnemonic, f"m/44'/60'/0'/{idx}", addr)
    except Exception:
        pass
        
    return None

def worker_batch(combos_chunk):
    for c in combos_chunk:
        # Arah CW: Jam 1 s.d 12
        res = check_phrase(c)
        if res: return res
        
        # Arah CW: Jam 12 first (12, 1, 2, ..., 11)
        res = check_phrase([c[11]] + list(c[0:11]))
        if res: return res
        
        # Arah CW: Jam 9 first (9, 10, 11, 12, 1, ..., 8)
        res = check_phrase(list(c[8:12]) + list(c[0:8]))
        if res: return res

    return None

def load_checkpoint():
    if os.path.exists(CHECKPOINT_FILE):
        try:
            with open(CHECKPOINT_FILE, "r") as f:
                return int(f.read().strip())
        except Exception:
            return 0
    return 0

def save_checkpoint(index_val):
    try:
        with open(CHECKPOINT_FILE, "w") as f:
            f.write(str(index_val))
    except Exception:
        pass

def main():
    total_space = 1
    for h in HOURS:
        total_space *= len(h)

    start_index = load_checkpoint()
    cpu_cores = mp.cpu_count()

    print("=" * 60)
    print("SOLVER V2: EXPANDED GRID + MULTI-PATH (WITH AUTO-CHECKPOINT)")
    print("=" * 60)
    print(f"Total permutasi unik dasar : {total_space:,}")
    print(f"Cores CPU aktif            : {cpu_cores}")
    
    if start_index > 0:
        print(f"Melanjutkan dari checkpoint: {start_index:,} / {total_space:,} ({(start_index/total_space)*100:.2f}%)")
    else:
        print("Memulai pencarian dari awal (0%)...")
    print("=" * 60 + "\n")

    pool = mp.Pool(processes=cpu_cores)
    start_time = time.time()

    generator = itertools.product(*HOURS)
    if start_index > 0:
        generator = itertools.islice(generator, start_index, None)

    chunk_size = 5000
    batch_total = chunk_size * cpu_cores

    checked_count = start_index
    matched = False

    try:
        while not matched:
            chunk = list(itertools.islice(generator, batch_total))
            if not chunk:
                break

            sub_chunks = [chunk[i:i + chunk_size] for i in range(0, len(chunk), chunk_size)]
            results = pool.map(worker_batch, sub_chunks)

            checked_count += len(chunk)
            elapsed = time.time() - start_time
            speed = (checked_count - start_index) / elapsed if elapsed > 0 else 0
            percent = (checked_count / total_space) * 100

            sys.stdout.write(f"\rProgres: {checked_count:,} / {total_space:,} ({percent:.2f}%) | Speed: {speed:,.0f} comb/s")
            sys.stdout.flush()

            # Simpan checkpoint otomatis berkala ke file
            if checked_count % 50000 < batch_total:
                save_checkpoint(checked_count)

            for r in results:
                if r:
                    matched = True
                    mnemonic, path, addr = r
                    print("\n\n" + "=" * 60)
                    print("[!] MATCH FOUND! KUNCI PRIVAT DITEMUKAN!")
                    print("=" * 60)
                    print(f"Mnemonic : {mnemonic}")
                    print(f"Path     : {path}")
                    print(f"Address  : {addr}")
                    print("=" * 60)
                    if os.path.exists(CHECKPOINT_FILE):
                        os.remove(CHECKPOINT_FILE)
                    break

    except KeyboardInterrupt:
        print(f"\n\n[!] Dihentikan sementara oleh user. Menyimpan checkpoint di {checked_count:,}...")
        save_checkpoint(checked_count)
    finally:
        pool.close()
        pool.join()

    if not matched and checked_count >= total_space:
        print("\n\nSelesai. Tidak ada kecocokan di ruang permutasi ini.")
        if os.path.exists(CHECKPOINT_FILE):
            os.remove(CHECKPOINT_FILE)

if __name__ == "__main__":
    main()
EOF
python precision_solver_v2.py