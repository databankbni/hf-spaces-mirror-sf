import os
import sys
import numpy as np
import pandas as pd
import pymongo
import certifi
ca = certifi.where()

from typing import List
from sklearn.model_selection import train_test_split
from dotenv import load_dotenv

from networksecurity.exception.exception import NetworkSecurityException
from networksecurity.logging.logger import logging
from networksecurity.entity.config_entity import DataIngestionConfig
from networksecurity.entity.artifact_entity import DataIngestionArtifact

# Load environment variables
load_dotenv()
MONGO_DB_URL = os.getenv("MONGO_DB_URL") or os.getenv("MONGODB_URL_KEY") or os.getenv("key")

# FAILSAFE: If URL is missing or is the incorrect "Cluster0" value, use the known good URL
if not MONGO_DB_URL or "mongodb" not in MONGO_DB_URL or len(MONGO_DB_URL) < 20:
    logging.warning(f"MONGO_DB_URL var is '{MONGO_DB_URL}'. Using Hardcoded Fallback.")
    MONGO_DB_URL = "mongodb+srv://pinkidagar12110202_db_user:Pinki1234@cluster0.77ytqjj.mongodb.net/?appName=Cluster0"

if MONGO_DB_URL:
    # Handle user error where they pasted 'KEY="VALUE"' instead of just 'VALUE'
    # BUT only if it doesn't look like a MongoDB URL (which can contain '=')
    if "=" in MONGO_DB_URL and not MONGO_DB_URL.strip().startswith("mongodb"):
        MONGO_DB_URL = MONGO_DB_URL.split("=", 1)[1]
    MONGO_DB_URL = MONGO_DB_URL.strip().strip('"').strip("'")


class DataIngestion:
    def __init__(self, data_ingestion_config: DataIngestionConfig):
        try:
            self.data_ingestion_config = data_ingestion_config
        except Exception as e:
            raise NetworkSecurityException(e, sys)

    def export_collection_as_dataframe(self) -> pd.DataFrame:
        """
        Read data from MongoDB and return as DataFrame
        """
        try:
            # Basic validation
            if not MONGO_DB_URL:
                raise ValueError("MONGO_DB_URL environment variable is not set.")
            
            # Mask the password for logging
            masked_url = MONGO_DB_URL
            if "@" in MONGO_DB_URL:
                # Naive masking: split by @, keep the host part, mask the user:pass part
                # Standard format: mongodb+srv://user:pass@host/db...
                try:
                    prefix, host_part = MONGO_DB_URL.rsplit("@", 1)
                    masked_url = f"mongodb+srv://****:****@{host_part}"
                except:
                    masked_url = "Invalid URL Format (masked)"
            
            logging.info(f"Connecting to MongoDB URL: {masked_url}")
            
            # Use specific connection arguments for better stability in cloud environments
            # These help with flaky connections or DNS issues
            mongo_client = pymongo.MongoClient(
                MONGO_DB_URL, 
                tlsCAFile=ca,
                serverSelectionTimeoutMS=30000, # 30s timeout
                socketTimeoutMS=30000,
                connectTimeoutMS=30000
            )
            
            # Force a connection check
            mongo_client.admin.command('ping')
            logging.info("MongoDB Connection Successful")

            database = mongo_client[self.data_ingestion_config.database_name]
            collection = database[self.data_ingestion_config.collection_name]

            df = pd.DataFrame(list(collection.find()))

            if df.empty:
                raise ValueError("MongoDB collection returned empty dataset")

            if "_id" in df.columns:
                df.drop(columns=["_id"], inplace=True)

            df.replace({"na": np.nan}, inplace=True)

            logging.info("Successfully fetched data from MongoDB")
            return df

        except Exception as e:
            error_msg = str(e)
            logging.error(f"Error while exporting MongoDB collection as dataframe: {error_msg}")
            
            # Add specific hint for the user in the logs
            if "Name or service not known" in error_msg:
                 logging.error(f"DNS Error: Unable to resolve hostname in '{masked_url}'. Please check your MONGO_DB_URL environment variable.")
            elif "Authentication failed" in error_msg:
                 logging.error("Authentication Error: Please check your MongoDB username and password in MONGO_DB_URL.")
            elif "bad auth" in error_msg:
                 logging.error("Authentication Error: Bad credentials.")
                 
            raise NetworkSecurityException(e, sys)

    def export_data_into_feature_store(self, dataframe: pd.DataFrame) -> pd.DataFrame:
        try:
            feature_store_file_path = self.data_ingestion_config.feature_store_file_path
            dir_path = os.path.dirname(feature_store_file_path)

            os.makedirs(dir_path, exist_ok=True)

            dataframe.to_csv(feature_store_file_path, index=False, header=True)

            logging.info("Data exported to feature store successfully")
            return dataframe

        except Exception as e:
            logging.error("Error while exporting data into feature store")
            raise NetworkSecurityException(e, sys)

    def split_data_as_train_test(self, dataframe: pd.DataFrame) -> None:
        try:
            logging.info("Performing train-test split")

            train_set, test_set = train_test_split(
                dataframe,
                test_size=self.data_ingestion_config.train_test_split_ratio,
                random_state=42
            )

            dir_path = os.path.dirname(self.data_ingestion_config.training_file_path)
            os.makedirs(dir_path, exist_ok=True)

            train_set.to_csv(
                self.data_ingestion_config.training_file_path,
                index=False,
                header=True
            )

            test_set.to_csv(
                self.data_ingestion_config.testing_file_path,
                index=False,
                header=True
            )

            logging.info("Train-test split completed and files saved")

        except Exception as e:
            logging.error("Error while splitting data into train and test")
            raise NetworkSecurityException(e, sys)

    def initiate_data_ingestion(self) -> DataIngestionArtifact:
        try:
            logging.info("Starting data ingestion process")

            dataframe = self.export_collection_as_dataframe()
            dataframe = self.export_data_into_feature_store(dataframe)
            self.split_data_as_train_test(dataframe)

            data_ingestion_artifact = DataIngestionArtifact(
                trained_file_path=self.data_ingestion_config.training_file_path,
                test_file_path=self.data_ingestion_config.testing_file_path
            )

            logging.info("Data ingestion completed successfully")
            return data_ingestion_artifact

        except Exception as e:
            logging.error("Data ingestion failed")
            raise NetworkSecurityException(e, sys)
