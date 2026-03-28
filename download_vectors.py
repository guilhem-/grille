#!/usr/bin/env python3
"""Télécharge les vecteurs de mots français pré-entraînés (fastText).

Source : CommonCrawl + Wikipedia, 300 dimensions, ~2M mots.
Fichier : cc.fr.300.vec.gz (~1.3 Go compressé → ~4.3 Go décompressé).

Usage :
  python download_vectors.py                    # Télécharge dans le répertoire courant
  python download_vectors.py -o /data/vectors/  # Répertoire de destination
  python download_vectors.py --skip-decompress  # Garder le .gz uniquement
"""

import argparse
import gzip
import os
import shutil
import sys
import urllib.request

URL = 'https://dl.fbaipublicfiles.com/fasttext/vectors-crawl/cc.fr.300.vec.gz'
FILENAME_GZ = 'cc.fr.300.vec.gz'
FILENAME = 'cc.fr.300.vec'


def main():
    parser = argparse.ArgumentParser(
        description='Télécharge les vecteurs de mots français (fastText)')
    parser.add_argument('-o', '--output-dir', type=str, default='.',
                        help='Répertoire de destination (défaut: .)')
    parser.add_argument('--skip-decompress', action='store_true',
                        help='Ne pas décompresser le fichier .gz')
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)
    gz_path = os.path.join(args.output_dir, FILENAME_GZ)
    vec_path = os.path.join(args.output_dir, FILENAME)

    # Check if already done
    if os.path.exists(vec_path):
        size_gb = os.path.getsize(vec_path) / 1_073_741_824
        print(f'Fichier déjà présent : {vec_path} ({size_gb:.1f} Go)')
        return

    # Download
    if os.path.exists(gz_path):
        size_gb = os.path.getsize(gz_path) / 1_073_741_824
        print(f'Archive déjà téléchargée : {gz_path} ({size_gb:.1f} Go)')
    else:
        print(f'Téléchargement de {URL}')
        print(f'Destination : {gz_path}')
        print(f'Taille estimée : ~1.3 Go (patience...)')
        print()

        try:
            urllib.request.urlretrieve(URL, gz_path + '.tmp', reporthook=_progress)
            print()  # newline after progress
            os.rename(gz_path + '.tmp', gz_path)
            size_gb = os.path.getsize(gz_path) / 1_073_741_824
            print(f'Téléchargement terminé : {size_gb:.1f} Go')
        except KeyboardInterrupt:
            print('\nInterrompu. Suppression du fichier partiel...')
            if os.path.exists(gz_path + '.tmp'):
                os.remove(gz_path + '.tmp')
            sys.exit(1)

    # Decompress
    if args.skip_decompress:
        print(f'Décompression ignorée (--skip-decompress).')
        print(f'Pour utiliser : python main.py --vectors {gz_path}')
        return

    print(f'Décompression vers {vec_path}...')
    try:
        with gzip.open(gz_path, 'rb') as f_in:
            with open(vec_path + '.tmp', 'wb') as f_out:
                shutil.copyfileobj(f_in, f_out)
        os.rename(vec_path + '.tmp', vec_path)
        size_gb = os.path.getsize(vec_path) / 1_073_741_824
        print(f'Décompression terminée : {vec_path} ({size_gb:.1f} Go)')
        print()
        print(f'Utilisation :')
        print(f'  python main.py -s 10 --theme MER --vectors {vec_path}')
    except KeyboardInterrupt:
        print('\nInterrompu. Suppression du fichier partiel...')
        if os.path.exists(vec_path + '.tmp'):
            os.remove(vec_path + '.tmp')
        sys.exit(1)


def _progress(block_num, block_size, total_size):
    """Progress callback for urlretrieve."""
    downloaded = block_num * block_size
    if total_size > 0:
        pct = min(100, downloaded * 100 / total_size)
        downloaded_mb = downloaded / 1_048_576
        total_mb = total_size / 1_048_576
        bar_len = 40
        filled = int(bar_len * pct / 100)
        bar = '█' * filled + '░' * (bar_len - filled)
        print(f'\r  {bar} {pct:5.1f}% ({downloaded_mb:.0f}/{total_mb:.0f} Mo)',
              end='', flush=True)
    else:
        downloaded_mb = downloaded / 1_048_576
        print(f'\r  {downloaded_mb:.0f} Mo téléchargés...', end='', flush=True)


if __name__ == '__main__':
    main()
