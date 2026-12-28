# Revue privée des missions — V3

Le raccordement réutilise les deux registres propriétaires existants, les 202 kristals et leur graphe, le validateur Kontexte et le dossier Tandem V2 (Kompose/Akor). Aucun catalogue, contenu, choix pédagogique, accès, runtime ou droit de publication n'est créé ou modifié par cette revue.

## Résultats constatés sur le dossier V2 transmis

| État | Étapes |
|---|---:|
| Rattachement déjà déclaré dans le propriétaire | 37 |
| Candidat identique dans Kontexte et Ekole-Quebec | 25 |
| Candidats propriétaires divergents | 5 |
| Candidat exact disponible uniquement dans Kontexte | 25 |
| Étape sans candidat recensé | 0 |
| Total | 92 |

17 missions, 55 étapes candidates (60 options), 10 missions historiquement bloquées par leur revue de sécurité, 7 missions dont les cartes sont disponibles. **55 étapes à revoir, zéro lien nouvellement approuvé.** Les 25 étapes affichées sans lien dans la couverture V2 disposaient déjà d'une entrée Kontexte. Les rapprochements sont par identifiants propriétaires exacts, versions et empreintes d'instruction, non par ressemblance automatique.

Les cinq divergences requièrent un arbitrage humain :

| Mission / étape | Kontexte | Ekole-Quebec |
|---|---|---|
| mystere-de-la-bibliotheque / mots-cles | qc-pri-fr-011 | qc-pri-fr-005 |
| mystere-de-la-bibliotheque / catalogue-images | qc-pri-ap-006 | qc-pri-ap-005 |
| pique-nique-des-saisons / choisir-lieu | qc-pri-us-002 | qc-pri-ma-021 |
| rallye-des-metiers / carte-village | qc-pri-us-002 | qc-pri-ma-021 |
| spectacle-des-histoires / representer | qc-pri-fr-026 | qc-pri-ad-009 |

Aucune autorisation ne découle du registre des anciennes missions à revoir : il n'est pas une validation d'enseignant, et la garde des dix missions demeure.

## Travail de l'enseignant

1. Lire `mission-revue.json` (ou le tableau de bord privé) : consigne, rôle, objectifs, preuves attendues, raisons et provenance exactes de chaque candidat; repérer les divergences.
2. Conserver une copie de la feuille `mission-decisions.json`. Par défaut tous les champs décisionnels restent non validés. Choisir `a_revoir` (aucune option), `ecarter` (aucune option, commentaire), ou `recommander` (une ou plusieurs options exactes, commentaire et critère observable pour chacune). Les décisions explicites exigent un pseudonyme au format `prof-...` et une attestation humaine; cela n'authentifie pas une autorité.
3. Vérifier cette copie avec la commande `check` : la revue en cours et les rapports V2 sont recalculés; une différence avec les sources hachées, versions, cartes ou graphes invalide la revue. Le résultat privé `mission-recommandations.json` garde les résultats et les propositions sans approuver les liens.
4. Facultatif, préparer le dossier candidat d'une mission disponible avec `handoff`. Toutes les décisions candidates de cette mission doivent être explicites. Le plan source garde ses `curriculum_ids` inchangés, les suggestions alimentent seulement `review.curriculum_candidates` du dossier privé compatible V2.
5. Dans Orgo, l'enseignant autorisé vérifie séparément les suggestions de rattachement, affichées en cases décochées initialement, ainsi que toutes les autres gardes Orgo et le parcours Tandem. Cette étape n'est pas exécutée automatiquement.

## Interface de commande avancée

Les chemins ci-dessous sont des exemples : adapter à l'organisation réelle locale. Employer un **nouveau dossier de destination privé**, hors dépôts propriétaires, et les rapports de la même préparation V2. Aucun écrasement de dossier existant n'est permis.

```powershell
$tool = Join-Path $root 'Ekole\tools\mission_review_v3.py'
$source = @(
  '--coverage', $coveragePath,
  '--graph', $graphPath,
  '--kontexte', (Join-Path $root 'Kontexte'),
  '--quebec', (Join-Path $root 'Ekole-Quebec'),
  '--kompose', (Join-Path $root 'Kompose'),
  '--akor', (Join-Path $root 'Akor')
)
& py -3 $tool plan @source --out $nouvelleRevuePrivee
if ($LASTEXITCODE -ne 0) { throw 'Revue échouée.' }
```

Après la revue humaine, vérifier les décisions sauvegardées dans un fichier privé distinct, sans remplacer les données propriétaires :

```powershell
$plan = Join-Path $nouvelleRevuePrivee 'mission-revue.json'
& py -3 $tool check @source --plan $plan --decisions $decisionsPrivees --out $nouveauControlePrive
if ($LASTEXITCODE -ne 0) { throw 'Décisions à revoir.' }
```

Passage facultatif vers Tandem V2 (aucune admission, aucun appel API) :

```powershell
& py -3 $tool handoff @source --plan $plan --decisions $decisionsPrivees --mission $mission --out $nouveauDossierPrive --confirm
if ($LASTEXITCODE -ne 0) { throw 'Dossier candidat refusé.' }
```

La sortie `liaison-mission/teacher-draft.json` est destinée à l'import privé dans Orgo par un enseignant autorisé. La provenance V3 comprend le hachage du dossier V2 d'origine, le condensat du plan, celui des décisions et l'identifiant de revue. Le contrat de la preuve V2 reste compatible, sans élargissement d'autorisation.

Tests : `python -m unittest discover -s tests -p test_mission_review_v3.py -v` dans Ekole, avec des dépôts propriétaires frères présents. Les six tests automatisés portent sur le rapprochement réel, la construction sans écrasement, la falsification de rapports, l'invalidation par changement propriétaire, les décisions explicites et la compatibilité du passage V2.
