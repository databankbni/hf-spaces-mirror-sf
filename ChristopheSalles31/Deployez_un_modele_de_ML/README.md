---
title: Deployez un modele de ML
emoji: 🤖
colorFrom: yellow
colorTo: yellow
sdk: gradio
sdk_version: 6.2.0
app_file: app.py
pinned: false
---

# Deployez un modele de ML

[Votre contenu actuel du README...]
# Application de Prédiction Machine Learning      
Cette application utilise un modèle pour faire des prédictions.

# Modèle  
Algorithme : Régression Logistique avec GridSearchCV  
Preprocessing : Pipeline avec ColumnTransformer (encoders + RobustScaler)  
Métrique : ROC-AUC  


# Gradio: une alternative à FastAPI
app.py contient une interface Gradio pour tester le modèle manuellement et obtenir une prédiction instantanée.  

Lancement de Gradio sur le cloud Hugging Face (ouvert à tous):  

cliquez sur https://huggingface.co/spaces/ChristopheSalles31/Deployez_un_modele_de_ML  
cliquez ensuite en haut à droite sur App  
indiquer les valeurs voulues pour chaque variable numérique  
et lorsque c'est le cas, choisissez une valeur dans le Menu déroulant pour les variables contraintes.  
Cliquez sur Prédire
Consultez les résultats et probabilités de démission:  
si proba=1, le salarié est considéré comme partant;  
si proba=0, le salarié est considéré comme restant.  

Gradio peut aussi être utilisée en tant qu'application locale avec:  
python app.py  
ou bien http://127.0.0.1:7860