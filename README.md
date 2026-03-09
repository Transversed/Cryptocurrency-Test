# CryptoCoin — Blockchain de test

Implémentation minimale d'une blockchain fonctionnelle avec réseau P2P,
wallets ECDSA, signatures, Proof-of-Work et un dashboard web.

---

## Architecture du projet

```
src/
  crypto/
    hash.py           # SHA-256 utilitaires
    keys.py           # Génération clés ECDSA, dérivation adresse
    signatures.py     # Signer / vérifier (SECP256k1)
  core/
    transaction.py    # Modèle Transaction + sérialisation
    block.py          # BlockHeader, Block, Merkle root
    state.py          # État des comptes (soldes, nonces)
    chain.py          # Blockchain, PoW, ajout/remplacement de chaîne
    validation.py     # Validation transaction, bloc, chaîne
    mempool.py        # Pool de transactions en attente
  p2p/
    messages.py       # Types de messages P2P + anti-boucle (message_id)
    node.py           # Nœud FastAPI : REST + WebSocket P2P
frontend/
  index.html          # SPA dashboard (HTML/CSS/JS)
  style.css
  app.js
tests/
  test_crypto.py      # Tests hash, clés, signatures
  test_core.py        # Tests transaction, bloc, chaîne, validation
  test_p2p.py         # Tests REST API + propagation P2P
main.py               # Point d'entrée CLI
requirements.txt
```

---

## Installation

### Prérequis
- Python 3.11+
- pip

### Mise en place de l'environnement

```bash
# Cloner le dépôt
git clone <url-du-repo>
cd Cryptomonnaie

# Créer et activer un environnement virtuel
python -m venv .venv

# Windows
.venv\Scripts\activate

# Linux / macOS
source .venv/bin/activate

# Installer les dépendances
pip install -r requirements.txt
```

---

## Lancer les nœuds

### Nœud unique (développement)

```bash
python main.py --port 8000
```

Accès :
- API REST : http://localhost:8000
- Dashboard : http://localhost:8000/ui
- WebSocket P2P : ws://localhost:8000/ws

### Réseau de 3 nœuds (démonstration)

Ouvrir 3 terminaux (avec `.venv` activé dans chacun) :

```bash
# Terminal 1 — nœud bootstrap
python main.py --port 8000

# Terminal 2 — se connecte au nœud 1
python main.py --port 8001 --peers ws://localhost:8000/ws

# Terminal 3 — se connecte aux deux autres
python main.py --port 8002 --peers ws://localhost:8000/ws ws://localhost:8001/ws
```

Chaque nœud dispose de son propre dashboard sur :
- http://localhost:8000/ui
- http://localhost:8001/ui
- http://localhost:8002/ui

---

## API REST — référence rapide

| Méthode | Route | Description |
|---------|-------|-------------|
| POST | `/wallet/new` | Générer un wallet (clé privée, publique, adresse) |
| GET | `/balance/{address}` | Solde et nonce d'une adresse |
| POST | `/transaction` | Soumettre une transaction signée |
| GET | `/mempool` | Transactions en attente |
| POST | `/mine` | Miner un bloc (PoW) |
| GET | `/chain` | Chaîne complète |
| GET | `/chain/{index}` | Bloc par index |
| GET | `/state` | Tous les soldes |
| GET | `/peers` | Pairs connectés |
| POST | `/peers/connect` | Connecter un nouveau pair |

### Exemples avec curl

```bash
# Créer un wallet
curl -X POST http://localhost:8000/wallet/new

# Vérifier un solde
curl http://localhost:8000/balance/CC<adresse>

# Soumettre une transaction
curl -X POST http://localhost:8000/transaction \
  -H "Content-Type: application/json" \
  -d '{"private_key": "<clé_privée>", "receiver": "CC<dest>", "amount": 10}'

# Miner un bloc
curl -X POST http://localhost:8000/mine \
  -H "Content-Type: application/json" \
  -d '{"miner_address": "CC<adresse_mineur>"}'

# Voir la chaîne
curl http://localhost:8000/chain

# Connecter un pair
curl -X POST http://localhost:8000/peers/connect \
  -H "Content-Type: application/json" \
  -d '{"peer_url": "ws://localhost:8001/ws"}'
```

---

## Exécuter les tests

```bash
# Tous les tests
pytest tests/ -v

# Module spécifique
pytest tests/test_crypto.py -v
pytest tests/test_core.py -v
pytest tests/test_p2p.py -v

# Avec rapport de couverture
pip install pytest-cov
pytest tests/ --cov=src --cov-report=term-missing
```

---

## Scénario de démonstration complet

Ce scénario reproduit une interaction réelle entre 3 nœuds.

### Étape 1 — Démarrer les 3 nœuds
```bash
# Terminal 1
python main.py --port 8000

# Terminal 2
python main.py --port 8001 --peers ws://localhost:8000/ws

# Terminal 3
python main.py --port 8002 --peers ws://localhost:8000/ws
```

### Étape 2 — Créer des wallets
```bash
# Wallet Alice (sur nœud 1)
curl -s -X POST http://localhost:8000/wallet/new

# Wallet Bob (sur nœud 2)
curl -s -X POST http://localhost:8001/wallet/new
```

### Étape 3 — Miner un bloc pour donner des fonds à Alice
```bash
curl -X POST http://localhost:8000/mine \
  -H "Content-Type: application/json" \
  -d '{"miner_address": "CC<adresse_alice>"}'
```

### Étape 4 — Vérifier la propagation du bloc
```bash
# Le bloc doit être visible sur les 3 nœuds
curl http://localhost:8001/chain
curl http://localhost:8002/chain
```

### Étape 5 — Alice envoie des coins à Bob
```bash
curl -X POST http://localhost:8000/transaction \
  -H "Content-Type: application/json" \
  -d '{"private_key": "<clé_privée_alice>", "receiver": "CC<adresse_bob>", "amount": 25}'
```

### Étape 6 — Vérifier la transaction dans le mempool
```bash
curl http://localhost:8001/mempool
curl http://localhost:8002/mempool
```

### Étape 7 — Miner le bloc (sur nœud 2)
```bash
curl -X POST http://localhost:8001/mine \
  -H "Content-Type: application/json" \
  -d '{"miner_address": "CC<adresse_alice>"}'
```

### Étape 8 — Vérifier les soldes sur tous les nœuds
```bash
curl http://localhost:8000/balance/CC<adresse_bob>
curl http://localhost:8002/balance/CC<adresse_bob>
```

---

## Modèle de données

### Transaction
```json
{
  "tx_id": "sha256(sender+receiver+amount+nonce+timestamp)",
  "sender": "CC<adresse>",
  "receiver": "CC<adresse>",
  "amount": 10.0,
  "nonce": 0,
  "timestamp": 1700000000.0,
  "public_key": "<clé_publique_hex>",
  "signature": "<signature_ecdsa_hex>"
}
```

### Block
```json
{
  "header": {
    "index": 1,
    "previous_hash": "<hash_du_bloc_précédent>",
    "merkle_root": "<racine_merkle_des_transactions>",
    "timestamp": 1700000000.0,
    "difficulty": 3,
    "nonce": 12345
  },
  "transactions": [...],
  "hash": "<sha256_de_header>"
}
```

---

## Règles de consensus

| Règle | Détail |
|-------|--------|
| **PoW** | `SHA256(block_header)` doit commencer par `000` (difficulté 3) |
| **Sélection de chaîne** | La chaîne la plus longue l'emporte |
| **Validation** | Hash, lien vers bloc précédent, Merkle root, toutes les transactions |
| **Anti-rejeu** | Chaque transaction possède un `nonce` croissant par adresse |
| **Anti-boucle P2P** | Chaque message possède un `message_id` UUID unique |

---

## Technologies

| Couche | Technologie |
|--------|------------|
| Crypto | ECDSA SECP256k1 (`ecdsa`), SHA-256, RIPEMD-160 |
| Backend | Python 3.11, FastAPI, Uvicorn |
| P2P | WebSockets (asyncio + aiohttp) |
| Frontend | HTML5, CSS3, JavaScript (vanilla) |
| Tests | pytest, pytest-asyncio, httpx |
