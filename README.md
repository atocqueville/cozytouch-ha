# Cozytouch (chauffe-eau) pour Home Assistant

Intégration pour les chauffe-eau Atlantic / Thermor / Sauter connectés à **Cozytouch** (API Overkiz), en **lecture et commandes**.
Elle reprend le comportement de l'intégration Overkiz officielle ; seule l'**authentification** change.

## Pourquoi
Avec l'intégration Overkiz officielle, la connexion finit par être perdue au bout de quelques mois et il faut ressaisir son mot de passe.
Ici :
- une session expirée se **reconnecte toute seule** ;
- un refus d'identifiants n'est considéré comme réel qu'après **3 refus étalés sur au moins 1 h** ; sinon, simple nouvel essai (maintenance, limite de débit, incident passager) ;
- chaque incident est **daté dans un journal**, visible dans les diagnostics (sans mot de passe ni jeton).

## Fonctions
- `water_heater` : consigne, modes éco / performance (boost) / électrique / arrêt (absence), marche-arrêt.
- Capteurs : températures, eau chaude restante, douches, puissance, énergie, durées de fonctionnement.
- Capteurs binaires : chauffe, absence, boost, manuel. Réglages : température cible, douches attendues.

## Installation (HACS)
Dépôt personnalisé → `https://github.com/atocqueville/cozytouch-ha` (catégorie Intégration), puis ajouter l'intégration « Cozytouch (chauffe-eau) ».

## Appareil pris en charge
`modbuslink:AtlanticDomesticHotWaterProductionMBLComponent` (+ capteur d'énergie associé). Non testé sur d'autres modèles.

## Développement
```bash
uv run pytest -q          # tests de la logique (auth, modes)
docker compose up -d      # HA de dev sur http://localhost:8124
```
