"""Create a local cosine-search index for the REACCEPT adaptation pilot."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from sentence_transformers import SentenceTransformer


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--device', default='cpu')
    args = parser.parse_args()
    rows = json.loads(args.database.read_text(encoding='utf-8'))
    model = SentenceTransformer(str(args.model), device=args.device, local_files_only=True)
    vectors = model.encode([r['product_diff'] for r in rows], batch_size=32,
                           normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    np.save(args.output, vectors, allow_pickle=False)
    written = args.output if args.output.suffix == '.npy' else Path(str(args.output) + '.npy')
    manifest = {'database_sha256': digest(args.database), 'model_weights_sha256': digest(args.model / 'model.safetensors'),
                'vectors_sha256': digest(written), 'count': len(rows), 'dimension': int(vectors.shape[1]),
                'max_sequence_length': model.max_seq_length, 'device': args.device,
                'model': 'sentence-transformers/all-MiniLM-L6-v2', 'normalization': 'l2'}
    written.with_suffix('.manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    main()
