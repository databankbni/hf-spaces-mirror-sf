import os
import sys

from networksecurity.exception.exception import NetworkSecurityException
from networksecurity.logging.logger import logging

from networksecurity.entity.artifact_entity import (
    DataTransformationArtifact,
    ModelTrainerArtifact,
)
from networksecurity.entity.config_entity import ModelTrainerConfig

from networksecurity.utils.ml_utils.model.estimator import NetworkModel
from networksecurity.utils.main_utils.utils import (
    save_object,
    load_object,
    load_numpy_array_data,
    evaluate_models,
)
from networksecurity.utils.ml_utils.metric.classification_metric import (
    get_classification_score,
)

from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import (
    RandomForestClassifier,
    GradientBoostingClassifier,
    AdaBoostClassifier,
)
import mlflow
import dagshub

# Make DagsHub/MLflow optional for deployment environments
# Make DagsHub/MLflow optional for deployment environments
try:
    # Check if token is available to avoid interactive prompt loop
    token = os.getenv("DAGSHUB_TOKEN")
    if token:
        # Handle user error where they pasted 'KEY="VALUE"' instead of just 'VALUE'
        if "=" in token:
            token = token.split("=", 1)[1]
        token = token.strip().strip('"').strip("'")
        
        # Update env var so dagshub.init reads the clean token
        os.environ["DAGSHUB_TOKEN"] = token
        os.environ["DAGSHUB_USER_TOKEN"] = token # Explicitly set USER_TOKEN as well
        
        logging.info(f"DAGSHUB_TOKEN found (length: {len(token)}). Authenticating...")

        # Authenticate explicitly to prevent interactive prompt
        try:
            dagshub.login(token=token)
        except Exception as login_error:
            logging.warning(f"dagshub.login failed: {login_error}. Proceeding with env vars.")
        
        # Initialize Dagshub
        # mlflow=True automatically configured MLflow tracking uri
        dagshub.init(repo_owner='pinkidagar18', repo_name='networksecurity', mlflow=True)
        logging.info("DagsHub/MLflow initialized successfully")
    else:
        # CRITICAL: Prevent interactive prompt if token is missing
        logging.warning("DAGSHUB_TOKEN not found. Skipping DagsHub/MLflow initialization.")
        logging.warning("To enable tracking, add DAGSHUB_TOKEN to your environment variables.")
        # Ensure interactive mode is disabled if possible
        os.environ["DAGSHUB_USER_TOKEN"] = "" 
        # Prevent dagshub from trying to prompt
        os.environ["DAGSHUB_CLIENT_ID"] = ""
except Exception as e:
    logging.warning(f"DagsHub/MLflow initialization skipped: {e}")
    logging.warning("MLflow tracking will be disabled")



class ModelTrainer:

    def __init__(
        self,
        model_trainer_config: ModelTrainerConfig,
        data_transformation_artifact: DataTransformationArtifact,
    ):
        try:
            self.model_trainer_config = model_trainer_config
            self.data_transformation_artifact = data_transformation_artifact
        except Exception as e:
            raise NetworkSecurityException(e, sys)

    def track_mlflow(self, model, classificationmetric, model_name=None, best_params=None, phase="train"):
        try:
            # Skip MLflow tracking if not properly initialized
            if not mlflow.get_tracking_uri():
                # Only log once per model phase to avoid spamming
                if not hasattr(self, '_logged_mlflow_warning'):
                    logging.warning(f"MLflow tracking skipped for {model_name} - not initialized")
                    self._logged_mlflow_warning = True
                return
                
            # If model_name is provided, use it as the run name. 
            # Otherwise, let MLflow generate a random name (or pass explicit None).
            with mlflow.start_run(run_name=model_name):
                # Log metrics
                mlflow.log_metric("f1_score", classificationmetric.f1_score)
                mlflow.log_metric("precision", classificationmetric.precision_score)
                mlflow.log_metric("recall", classificationmetric.recall_score)
                mlflow.log_metric("accuracy", classificationmetric.accuracy_score)
                
                # Log hyperparameters if provided
                if best_params:
                    mlflow.log_params(best_params)
                
                # Set tags for better organization
                mlflow.set_tag("model_type", model.__class__.__name__)
                mlflow.set_tag("phase", phase)
                mlflow.set_tag("framework", "scikit-learn")
                mlflow.set_tag("project", "NetworkSecurity-PhishingDetection")

                # Log the model
                mlflow.sklearn.log_model(model, "model")
        except Exception as e:
            logging.warning(f"MLflow tracking failed for {model_name}: {e}")
            # Don't raise exception - allow training to continue without MLflow

    def train_model(self, X_train, y_train, X_test, y_test):
        try:
            models = {
                "Random Forest": RandomForestClassifier(),
                "Decision Tree": DecisionTreeClassifier(),
                "Gradient Boosting": GradientBoostingClassifier(),
                "Logistic Regression": LogisticRegression(max_iter=1000),
                "AdaBoost": AdaBoostClassifier(),
            }

            params = {
                "Decision Tree": {
                    "criterion": ["gini", "entropy", "log_loss"],
                },
                "Random Forest": {
                    "n_estimators": [16, 32, 64, 128],
                },
                "Gradient Boosting": {
                    "learning_rate": [0.1, 0.01],
                    "n_estimators": [64, 128],
                },
                "Logistic Regression": {},
                "AdaBoost": {
                    "learning_rate": [0.1, 0.01],
                    "n_estimators": [64, 128],
                },
            }

            model_report = evaluate_models(
                X_train=X_train,
                y_train=y_train,
                X_test=X_test,
                y_test=y_test,
                models=models,
                param=params,
            )

            best_model_score = max(model_report.values())
            best_model_name = list(model_report.keys())[
                list(model_report.values()).index(best_model_score)
            ]

            best_model = models[best_model_name]
            logging.info(f"Best model selected: {best_model_name}")

            # Iterate through all models to log them to MLflow
            for model_name, model in models.items():
                logging.info(f"Logging metrics for model: {model_name}")
                
                # Get the best parameters for this model
                best_params = model.get_params()
                
                # Train metrics
                y_train_pred = model.predict(X_train)
                train_metric = get_classification_score(
                    y_true=y_train, y_pred=y_train_pred
                )
                self.track_mlflow(
                    model, 
                    train_metric, 
                    model_name=f"{model_name}_train",
                    best_params=best_params,
                    phase="train"
                )

                # Test metrics
                y_test_pred = model.predict(X_test)
                test_metric = get_classification_score(
                    y_true=y_test, y_pred=y_test_pred
                )
                self.track_mlflow(
                    model, 
                    test_metric, 
                    model_name=f"{model_name}_test",
                    best_params=best_params,
                    phase="test"
                )

            # --- CRITICAL FIX: Calculate metrics for the BEST model specifically for the artifact ---
            logging.info(f"Calculating final metrics for the best model: {best_model_name}")
            y_train_pred = best_model.predict(X_train)
            classification_train_metric = get_classification_score(y_true=y_train, y_pred=y_train_pred)
            
            y_test_pred = best_model.predict(X_test)
            classification_test_metric = get_classification_score(y_true=y_test, y_pred=y_test_pred)
            # --------------------------------------------------------------------------------------

            # Load preprocessor
            preprocessor = load_object(
                file_path=self.data_transformation_artifact.transformed_object_file_path
            )

            model_dir_path = os.path.dirname(
                self.model_trainer_config.trained_model_file_path
            )
            os.makedirs(model_dir_path, exist_ok=True)

            network_model = NetworkModel(
                preprocessor=preprocessor,
                model=best_model,
            )

            save_object(
                file_path=self.model_trainer_config.trained_model_file_path,
                obj=network_model,
            )
            # Save strictly the best model for other uses if needed
            save_object("final_model/model.pkl", best_model)

            model_trainer_artifact = ModelTrainerArtifact(
                trained_model_file_path=self.model_trainer_config.trained_model_file_path,
                train_metric_artifact=classification_train_metric,
                test_metric_artifact=classification_test_metric,
            )

            logging.info(f"Model trainer artifact: {model_trainer_artifact}")
            return model_trainer_artifact

        except Exception as e:
            raise NetworkSecurityException(e, sys)

    def initiate_model_trainer(self) -> ModelTrainerArtifact:
        try:
            train_arr = load_numpy_array_data(
                self.data_transformation_artifact.transformed_train_file_path
            )
            test_arr = load_numpy_array_data(
                self.data_transformation_artifact.transformed_test_file_path
            )

            X_train, y_train = train_arr[:, :-1], train_arr[:, -1]
            X_test, y_test = test_arr[:, :-1], test_arr[:, -1]

            return self.train_model(X_train, y_train, X_test, y_test)

        except Exception as e:
            raise NetworkSecurityException(e, sys)
