# Charte des couleurs d’Ékole

La couleur remplit trois rôles dans l’interface. Les tons crème structurent la page, le vert forêt guide les actions et un accent discret aide à reconnaître la famille d’une matière. Le nom de la matière et son icône restent visibles dans les raccourcis, les listes et les cartes.

## Palette du campus

| Couleur | Valeur | Usage |
| --- | --- | --- |
| Crème | `#F5F3EC` | Fond d’écran |
| Ivoire | `#FFFDF7` | Cartes, menus, champs et panneaux |
| Charbon vert | `#23352C` | Texte principal |
| Vert grisé | `#4F6258` | Texte secondaire |
| Vert forêt | `#123A32` | Bandeau d’accueil et de parcours |
| Vert action | `#1D5E4D` | Boutons principaux, rubrique active de la navigation et repère de focus |
| Vert pâle | `#E4EEE3` | Survol ou ouverture d’une section |
| Or pâle | `#F7DFA0` | Accent et bouton sur le bandeau vert forêt |

Dans l’en-tête, chaque lien du menu a un contour distinct. La rubrique active a un fond vert action et un libellé blanc. Le logo est posé directement sur le fond ivoire.

## Accents de matière

L’accent colore le fond du pictogramme et son trait. Les libellés et les surfaces gardent les couleurs communes, y compris dans les filtres. Deux matières d’une même famille partagent l’accent et se distinguent par leur nom et, quand il y a lieu, leur icône.

| Famille | Accent | Fond / trait | Matières |
| --- | --- | --- | --- |
| Langues | Argile | `#F4E5DE` / `#784436` | Français, anglais, langues secondes et intégration linguistique |
| Mathématique et sciences | Sauge | `#EDF2DF` / `#38542C` | Mathématique, science et technologie |
| Arts | Ocre | `#F5EAD0` / `#6C4D28` | Arts plastiques, art dramatique, musique et danse |
| Société | Bleu brume | `#E6EFEE` / `#325958` | Géographie, histoire, culture et citoyenneté |
| Mouvement et santé | Mauve grisé | `#EEE9F4` / `#594571` | Éducation physique et à la santé |

Une matière inconnue utilise le pictogramme de livre et les tons neutres du thème. Pour ajouter une matière, l’associer à une famille existante dans la configuration, puis vérifier sa présentation dans le raccourci, la liste et la carte. [Règles d’attribution](../site/app.js) · [Palette du campus](../site/campus.css)

## Messages d’état

Pour un message d’état, utiliser les couleurs fonctionnelles du thème avec un libellé explicite. Un pictogramme peut renforcer le message. Le tableau donne les couleurs de texte du thème clair. Le thème sombre dispose de ses propres valeurs.

| État | Couleur de texte | Exemple de libellé |
| --- | --- | --- |
| Réussite | Vert `#236342` | Réponse correcte |
| Attention | Ambre `#855000` | Contenu à valider |
| Erreur | Rouge `#A02535` | Réponse non enregistrée |
| Information | Bleu `#245E87` | Exercice disponible |

Les jetons fonctionnels sont partagés. La palette du campus et les accents de matière sont appliqués dans le portail et l’espace apprenant. [Jetons de thème](../site/facet/tokens.css)
