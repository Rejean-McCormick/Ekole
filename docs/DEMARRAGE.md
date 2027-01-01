# Démarrer Ékole

Ékole Core fournit le portail, la vue élève et l’éditeur local. Choisissez le pack selon le cours visé. Pour une vue des outils qui interviennent avant ou après le moteur, ouvrez [L’écosystème Ékole](ECOSYSTEME.md).

## Choisir le pack

Placez le moteur `ekole` et le pack dans des dossiers frères. Les lanceurs attendent `ekole-quebec` pour [Ékole Québec](https://github.com/Rejean-McCormick/Ekole-Quebec/blob/main/README.md) et `ecole-pastorale` pour [Ékole Pastorale](https://github.com/Rejean-McCormick/Ekole-Pastorale/blob/main/README.md). Le moteur se lance avec Python 3.10 ou plus récent.

| Pack | Portail | Vue élève | Éditeur |
| --- | --- | --- | --- |
| Québec | `http://127.0.0.1:21150/` | `/eleve/` | Port 21151 |
| Pastorale | `http://127.0.0.1:21153/` | `/eleve/` | Port 21154 |

Utilisez le lanceur du pack pour obtenir ses ports et options par défaut. Le lien privé de l’éditeur est affiché dans le terminal. L’éditeur s’ouvre en lecture seule par défaut. Activez `--edition` seulement pour le travail d’édition local voulu.

## Vérifier ou lancer le moteur directement

Depuis le dépôt du moteur, vérifiez les manifestes sans lancer de serveur :

```sh
python launcher.py --contenu ../ekole-quebec --verifier
python launcher.py --contenu ../ecole-pastorale --verifier
```

Pour ouvrir uniquement le portail Québec :

```sh
python launcher.py --contenu ../ekole-quebec --sans-editeur
```

Si les deux packs sont présents, indiquez un chemin explicite. `--contenu auto` refuse de choisir entre eux. `--contenu none` démarre le moteur seul. Le moteur utilise 21150 et 21151 par défaut (`launcher.py`). Pour reproduire les ports Pastorale sans son lanceur, ajoutez `--port 21153 --port-editeur 21154`. Le lanceur Pastorale accepte également `--core CHEMIN` ou `EKOLE_CORE_PATH` si le Core est ailleurs. Les packs peuvent être vérifiés à partir de chemins explicites sans renommer leurs dossiers.

## Vérifier les satellites

- Pastorale : dans son dépôt, `python demarrer_pastorale.py --verifier`. Pour une copie de sources sans `build/v9`, suivre le guide de validation propriétaire avant les tests. Le portail peut afficher le catalogue candidat ; les 32 leçons non approuvées restent réservées à la revue.
- Kalendar : application familiale autonome du dépôt Ekole-Kalendar, sans compte ni accès aux élèves. Depuis ce dépôt, `npm run check:assets` vérifie le logo original et ses références ; `npm test` teste les fonctions et les calendriers locaux. Si l’asset est absent du snapshot, retrouver l’original plutôt que le remplacer. Conserver l’origine navigateur utilisée pour les réglages privés.
- Wormhole : le navigateur de démonstration catalogue les deux écoles ; ses références ne garantissent pas un raccord aux services locaux. Ne pas transmettre de ticket enseignant ni de données familiales par une URL de navigation.

## Navigation au clavier

Dans le portail, l’espace élève, l’aperçu des missions et l’atelier enseignant, l’explorateur permet de rejoindre une commande de la page courante. La recherche annonce le nombre de résultats. Après la remise d’un exercice, le focus rejoint le résultat.

Au début de la page, appuyez sur Tab pour atteindre **Aller au contenu principal**, puis sur Tab pour **Explorer la page**. Ouvrez l’explorateur avec Entrée et cherchez un nom ou choisissez une catégorie. Sélectionnez un résultat pour y placer le focus. Une seconde pression sur Entrée active la commande. Échap ferme l’explorateur et ramène au bouton d’ouverture.

**Essai local du 31 décembre 2026.** Les quatre interfaces ont passé les vérifications au clavier. La remise d’un exercice fictif a aussi été vérifiée séparément. Les vérifications ont porté sur l’ouverture, le champ de recherche, le retour du focus et le raccourci vers le contenu principal. Les essais avec un lecteur d’écran et une plage braille restent à faire.

## Retrouver une fonction

- Pour visiter un exemple élève et enseignant, suivez [la visite de la division](../visite-client/LISEZ-MOI.md).
- Pour utiliser les brouillons, les activités locales ou les visuels, suivez [le guide auteur et publication](AUTEUR_ET_PUBLICATION.md).
- Pour préparer des situations, ouvrez [la banque PRF-22](../banques/prf22/README.md) sur le port enseignant.
- Pour reproduire une mission fictive, suivez [l’aperçu Tandem P1](TANDEM_EKOLE_ORGO_PREVIEW_P1.md) ou [le lot multicanal](architecture-collaborative/11_LOT_CODE_MULTICANAL_2026_11_11.md). Le premier ouvre un aperçu enseignant. Le second prépare un plan et des cartes pour revue.

Si un port est occupé, identifiez le service présent et choisissez un autre port avec `--port` ou `--port-editeur` si nécessaire. Les anciens ports 8765/8766 et 8775/8776 appartiennent aux guides et versions historiques. Le registre C0 réserve 21152 à OpsConsole ; le code de l’[OpsConsole historique](../legacy/opsconsole/README.md) reste séparé, il n’est ni une dépendance ni une preuve de service actif. Le service Core écoute sur la boucle locale. Une classe hébergée exige une infrastructure et des droits distincts, décrits dans la [recette collaborative](architecture-collaborative/09_FEUILLE_DE_ROUTE_ET_RECETTE.md).
