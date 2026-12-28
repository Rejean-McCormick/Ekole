# Ékole — cartographie des médias et composition statique

Référence de travail du 14 décembre 2026, issue des snapshots Ékole et des audits locaux Packs 006 et 008. Le Pack 009 est un candidat de prévisualisation, pas une validation réelle de son rendu. Cette note complète les contrats propriétaires et ne change aucun droit de publication.

## Ce qu'il faut comprendre avant de développer

Ékole est le moteur pédagogique commun, les packs Québec et Pastorale possèdent leurs cours et autorisations, et les ateliers visuels produisent des variantes réutilisables. La publication n'est pas la production. Un fichier absent du snapshot, du catalogue ou du dossier publié peut exister dans un lot de production voisin. Inversement, la présence physique ne vaut ni approbation ni qualité pédagogique.

L'objectif immédiat est de composer et d'afficher correctement les matériaux déjà produits, même si certains cours sont encore des brouillons. Ne pas déclencher de génération d'images ou de rédaction de masse pour compenser une lacune de résolution des ressources.

## Cartographie physique (poste Windows)

Racine observée : `C:\mycode\Ekole`. Les chemins ci-dessous sont relatifs à cette racine, à vérifier sur la révision locale.

| Niveau | Chemin | Rôle |
|---|---|---|
| Déclaration | `ekole-quebec/kristals/<cours_id>/experience/RESSOURCES_VISUELLES.json` | Slots, placement, texte alternatif, prompt conceptuel, statut |
| Image canonique | `ekole-quebec/kristals/<cours_id>/experience/images/<slot>.<ext>` | Fichier de cours (PNG, JPEG, WebP) |
| Revue canonique | `ekole-quebec/publications/visuels/<cours_id>.json` | Nom et SHA-256 du fichier publié, selon `visuals.py` |
| Variante exposable par le moteur | `ekole-quebec/publications/visuels-themes/<theme>/<cours_id>/<slot>.webp` | Résolution par `visuels_themes.py`, sur les slots déclarés |
| Lot Québec | `Atelier-Images/donnees/ecole-quebec/-lots/<theme>/<matiere>/<cours_id>/<slot>.webp` | Banque de production, y compris les thèmes non transférés au pack |
| Collection alternative Québec | `Atelier-Images/donnees/ecole-quebec/collections/replicate-klein-4b/lots/<theme>/<matiere>/<cours_id>/<slot>.webp` | Autres rendus; ne pas sélectionner automatiquement |
| Versions Pastorale | `Atelier-Images/donnees/ecole-pastorale/qualites/g1/versions/<version>/lots/<style>/<groupe>/<cours_id>/<slot>.webp` | Variantes versionnées, concept et situation |
| Autres rendus Pastorale | `Atelier-Images/donnees/ecole-pastorale/lots/` et `comparaisons/` | Candidats supplémentaires, non équivalents par défaut aux versions g1 |
| Personnages | `ekole-quebec/personnages/` | Catalogue et ressources propres au pack |
| Banques voisines | `Atelier-Images/donnees/personnages/`, `Ekole_Avatars_Decoupes/`, `Kolor/projet/` | Candidats à identifier par contrat; ne pas confondre avec les illustrations de cours |
| Marque | `ekole/site/brand-logo.svg` | Logo du portail |

Dans le moteur, `visuals.py` vérifie notamment le SHA-256 des visuels canoniques approuvés. `visuels_themes.py` superpose à l'inventaire public canonique les variantes thématiques présentes pour les slots déclarés et produit des URL avec `?theme=`. Ce comportement de lecture n'est pas une autorisation générale de publication des lots bruts ou des cours protégés.

## Inventaire observé (Pack 008)

13 292 fichiers visuels recensés dans le périmètre, 11 077 empreintes distinctes, aucun pointeur LFS détecté. 7 980 fichiers sous `Atelier-Images/donnees` (toutes banques et variantes confondues). Les champs de décodage de l'inventaire sont vides : ces nombres attestent une présence de fichiers, pas une validation raster ou une sélection éditoriale.

### Québec

| Thème | Dossier publié `visuels-themes` | Lot `-lots` |
|---|---:|---:|
| Camping | 259 | 400 |
| Jardinage | 351 | 400 |
| Jazz | 246 | 400 |
| Rivière (`riviere`) | 0 | 253 |
| Vélo (`velo`) | 0 | 162 |
| Marche | 0 | 37 |
| Total | 856 | 1 652 |

Camping, jardinage et jazz possèdent chacun 400 fichiers pour 200 cours dans `-lots`. Le pack Québec contient 202 cours; ne pas confondre couverture du lot et couverture intégrale du pack. 402 slots sont déclarés; 15 ont un candidat canonique, 389 un candidat dans les variantes publiées, 391 au moins l'un des deux (union, non somme). Des collections alternatives existent aussi pour `cuisine`, `espace`, `grenier`, `neige` (400 fichiers chacune) et d'autres thèmes. Elles ne sont pas encore intégrées au Pack 009.

### Pastorale

Les 12 styles g1 suivants ont chacun 64 fichiers, soit 32 cours × 2 slots : `aquarelle`, `ceramique-emaillee`, `diorama-isometrique`, `enluminure`, `fusain`, `gravure-bois`, `huile-toile`, `mosaique-byzantine`, `neon-futuriste`, `papier-decoupe`, `pastel-sec`, `vitrail`. Total : 768 fichiers versionnés. Le Pack 006 ne consultait pas cette banque : zéro illustration de leçon importée ne signifiait pas zéro illustration produite.

### Personnages

3 344 références du catalogue Québec : 304 illustrations libres présentes au chemin canonique, 3 040 références sans candidat canonique. Les autres banques contiennent des candidats mais un nom de fichier similaire n'établit pas l'identité d'un personnage ou d'une pose. Pas de copie aveugle ni de conclusion que tout reste à générer.

## Contrat de composition pour Ekole Static

- `ekole-static` est un dépôt frère indépendant, outil local de production en anglais. Une édition est monolingue (premières éditions `fr-CA`); la langue de publication est extensible et distincte de la langue de l'outil. Pas de traduction implicite.
- Clé de résolution : pack + cours ID + slot + thème/style + version/collection lorsque nécessaire. Respecter les identifiants et gérer la casse explicitement (Pastorale IDs en majuscules dans le pack, minuscules dans les lots). Préserver le placement et le texte alternatif issus du manifeste lorsque disponibles.
- Pack 009 : aperçu privé, choix d'un thème, priorité aux variantes du portail puis au même thème dans `-lots`; Pastorale dans g1. Pas de mélange silencieux de thèmes; seules les illustrations de soutien non thématiques déclarées peuvent être prises à la source canonique. Les doublons identiques sont acceptables; les versions divergentes au même niveau sont ambiguës et demandent revue. Les autres collections nécessitent encore intégration explicite.
- Les fichiers sont copiés dans un nouveau site autonome; ne jamais exposer directement une banque de production, les prompts, les brouillons, les sauvegardes ou les dossiers enseignants. Le mode `PRIVATE_REVIEW_NEVER_PUBLISH` reste local; un export public doit passer les gates du pack et de ses médias. Aucun compte, aucune API applicative ni base de données côté visiteur.
- Tenir un registre par slot : source relative, thème, version, SHA-256, disponibilité, décodage, correspondance sémantique, placement, statut de revue et preuve d'affichage. Distinguer `ABSENT_DU_SNAPSHOT`, `ABSENT_DU_CHEMIN_CANONIQUE`, `CANDIDAT_AILLEURS`, `AMBIGU`, `NON_APPROUVE`, `RENDU_VALIDE`. Un PASS réseau n'est pas une revue pédagogique.
- Playwright : vérifier les images effectivement visibles dans les leçons, leur `naturalWidth`, leur placement, le rendu mobile, le texte alternatif et les requêtes externes; captures représentatives et vérification des erreurs. Le Pack 006 a validé 254 pages privées, 1 340 modules, 319 rasters importés (304 personnages et 15 illustrations), logos des deux écoles. Le Pack 009 reste à valider sur les vrais fichiers.

## Sources et limites

- Snapshot `znapshot_ekole_12140927.zip` : `README.md`, `docs/ECOSYSTEME.md`, `docs/AUTEUR_ET_PUBLICATION.md`, `visuals.py`, `visuels_themes.py`.
- `review-report.json` (Pack 006), `preuves_ekole_static_pack008_20261214_162335_336.zip` (`summary.json`, `inventory.csv`, `references.json`).
- `Ekole_Pack_009_Theme_Preview.zip` : `patch/ekole_static/themed_review.py` et README (candidat, essais synthétiques uniquement à ce stade).
- Le dépôt Iconik n'a pas été fourni en snapshot : son identité, son emplacement et ses contrats internes doivent être vérifiés sur le poste; ne pas présumer qu'il est le même dépôt que `Atelier-Images`.

## Reprise du 27 décembre 2026 — compléter le diagnostic sans regénérer

Le SmartDump de reprise contient cette fois un snapshot de code Iconik. Sous `compat/ekole/donnees/ecole-pastorale/`, ses 898 fichiers observés sont des empreintes de prompts (858), des revues HTML (15), des plans CSV (13) et des fichiers texte (12). Il n’embarque aucun raster dans ce sous-périmètre. Le comptage historique des 768 images g1 ci-dessus ne doit donc ni être remplacé par zéro ni être déclaré vérifié sur le poste à partir de ce seul export.

Avant de qualifier un lot visuel :

1. Retrouver la banque propriétaire sur le poste à partir de la cartographie physique et des identifiants de collection/version. Conserver les décisions et les variantes existantes.
2. Établir pour chaque slot le fichier résolu, son SHA-256 et son statut de revue ; vérifier la correspondance avec le cours, le style et la version. Si le fichier est absent de cette capture, le noter comme tel. Une empreinte de prompt ne prouve pas la présence de son rendu.
3. Tester la lecture et le rendu sur un aperçu privé, sans publier, téléverser ou régénérer automatiquement. La revue éditoriale et les droits restent chez les propriétaires.

Le logo Kalendar est un asset de marque distinct, `assets/logo-kalendar.svg` dans son dépôt autonome. Son absence fait échouer le test de marque dans le snapshot code examiné. La commande `npm run check:assets` de Kalendar rend l'écart explicite : restaurer le logo source autorisé, sans le recréer à partir du test et sans affaiblir celui-ci.
