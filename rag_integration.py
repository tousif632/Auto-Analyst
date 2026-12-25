import os
os.environ["OPENBLAS_NUM_THREADS"] = "1"
import json
import time
import hashlib
import pandas as pd
import numpy as np
from typing import List, Dict, Any, Optional
import chromadb
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_chroma import Chroma
from langchain_core.documents import Document
from config import Config


class RAGIntegration:
    def __init__(self, collection_name: str = "auto_analyst", persist_dir: str = "vector_store"):
        self.persist_dir = persist_dir
        self.collection_name = collection_name
        os.makedirs(persist_dir, exist_ok=True)

        self.embeddings = GoogleGenerativeAIEmbeddings(
            model="models/gemini-embedding-001",
            google_api_key=Config.GOOGLE_API_KEY
        )

        self.client = chromadb.PersistentClient(path=persist_dir)

        self.vectorstore = Chroma(
            client=self.client,
            collection_name=collection_name,
            embedding_function=self.embeddings,
        )

    def _add_documents_safely(self, vectorstore, documents: List[Document], batch_size: int = 4, delay: float = 1.2):
        """Add documents in small batches with rate-limiting pauses and exponential backoff retry."""
        for i in range(0, len(documents), batch_size):
            batch = documents[i : i + batch_size]
            max_retries = 3
            for attempt in range(max_retries):
                try:
                    vectorstore.add_documents(batch)
                    if i + batch_size < len(documents):
                        time.sleep(delay)
                    break
                except Exception as e:
                    err_str = str(e)
                    if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str or "quota" in err_str.lower():
                        if attempt < max_retries - 1:
                            # Wait for rate limit window to reset (Google free tier quota reset)
                            wait_time = 20
                            time.sleep(wait_time)
                        else:
                            raise e
                    else:
                        raise e

    # ------------------------------------------------------------------
    # Method 1: index_dataframe
    # ------------------------------------------------------------------
    def index_dataframe(self, df: pd.DataFrame, source_name: str, chunk_size: int = 10, max_rows: int = 100) -> int:
        """Index a pandas DataFrame into the vectorstore in chunks of rows with free-tier quota safety."""
        # Check if already indexed to save free-tier quota
        try:
            coll = self.client.get_collection(self.collection_name)
            if coll.count() > 0:
                return coll.count()
        except Exception:
            pass

        # Sample rows if dataframe is large to stay safely within Google Free Tier token limits (30k tokens/min)
        sample_df = df.head(max_rows) if len(df) > max_rows else df

        documents = []
        for i in range(0, len(sample_df), chunk_size):
            chunk = sample_df.iloc[i : i + chunk_size]
            rows_text_parts = []
            for row_idx, (_, row) in enumerate(chunk.iterrows()):
                rows_text_parts.append(f"Row {i + row_idx}: {row.to_dict()}")
            text = "\n".join(rows_text_parts)
            metadata = {
                "source": source_name,
                "row_start": i,
                "type": "dataframe",
            }
            documents.append(Document(page_content=text, metadata=metadata))

        if documents:
            self._add_documents_safely(self.vectorstore, documents, batch_size=4, delay=1.5)

        return len(documents)

    # ------------------------------------------------------------------
    # Method 2: index_mongodb_docs
    # ------------------------------------------------------------------
    def index_mongodb_docs(self, docs: list, collection_name: str) -> int:
        """Index a list of MongoDB documents (dicts) into the vectorstore."""
        documents = []
        for doc in docs:
            try:
                text = json.dumps(doc, default=str)
            except Exception:
                text = str(doc)
            metadata = {
                "source": f"mongodb:{collection_name}",
                "type": "mongodb_doc",
            }
            documents.append(Document(page_content=text, metadata=metadata))

        if documents:
            self._add_documents_safely(self.vectorstore, documents, batch_size=4, delay=1.2)

        return len(documents)

    # ------------------------------------------------------------------
    # Method 3: index_redis_keys
    # ------------------------------------------------------------------
    def index_redis_keys(self, redis_conn, sample_size: int = 100) -> int:
        """Scan up to sample_size keys from Redis and index their values."""
        documents = []
        keys_scanned = 0
        cursor = 0

        while keys_scanned < sample_size:
            batch = min(sample_size - keys_scanned, 100)
            cursor, keys = redis_conn.scan(cursor=cursor, count=batch)
            for key in keys:
                if keys_scanned >= sample_size:
                    break
                try:
                    key_str = key.decode("utf-8") if isinstance(key, bytes) else key
                    key_type = redis_conn.type(key).decode("utf-8") if isinstance(redis_conn.type(key), bytes) else redis_conn.type(key)

                    if key_type == "string":
                        raw = redis_conn.get(key)
                        value = raw.decode("utf-8") if isinstance(raw, bytes) else str(raw)
                    elif key_type == "hash":
                        raw = redis_conn.hgetall(key)
                        value = {
                            (k.decode("utf-8") if isinstance(k, bytes) else k): (
                                v.decode("utf-8") if isinstance(v, bytes) else v
                            )
                            for k, v in raw.items()
                        }
                        value = json.dumps(value, default=str)
                    elif key_type == "list":
                        raw = redis_conn.lrange(key, 0, -1)
                        value = [item.decode("utf-8") if isinstance(item, bytes) else item for item in raw]
                        value = json.dumps(value, default=str)
                    elif key_type == "set":
                        raw = redis_conn.smembers(key)
                        value = [item.decode("utf-8") if isinstance(item, bytes) else item for item in raw]
                        value = json.dumps(value, default=str)
                    elif key_type == "zset":
                        raw = redis_conn.zrange(key, 0, -1, withscores=True)
                        value = [
                            (m.decode("utf-8") if isinstance(m, bytes) else m, s)
                            for m, s in raw
                        ]
                        value = json.dumps(value, default=str)
                    else:
                        value = f"<unsupported type: {key_type}>"

                    text = f"Key: {key_str}\nType: {key_type}\nValue: {value}"
                    metadata = {"source": "redis", "type": "redis_key"}
                    documents.append(Document(page_content=text, metadata=metadata))
                except Exception as e:
                    # Skip keys that can't be read
                    pass
                keys_scanned += 1

            if cursor == 0:
                break

        if documents:
            self._add_documents_safely(self.vectorstore, documents, batch_size=4, delay=1.2)

        return len(documents)

    # ------------------------------------------------------------------
    # Method 4: index_ml_knowledge
    # ------------------------------------------------------------------
    def index_ml_knowledge(self) -> int:
        """Index hardcoded ML algorithm knowledge into a separate 'ml_knowledge' collection."""
        ml_algorithms = [
            {
                "name": "Logistic Regression",
                "type": "classification",
                "best_for": "Binary or multi-class classification on linearly separable data; interpretable baselines",
                "pros_cons": "Pros: Fast, interpretable, works well with high-dimensional data. Cons: Assumes linearity, may underfit complex patterns",
                "hyperparams": "C (regularization strength), penalty (l1/l2/elasticnet), solver, max_iter",
                "sklearn_class": "sklearn.linear_model.LogisticRegression",
            },
            {
                "name": "Random Forest",
                "type": "classification/regression",
                "best_for": "Tabular data with mixed feature types; robust to outliers and missing values",
                "pros_cons": "Pros: Handles non-linearity, feature importance, low variance. Cons: Slow on large datasets, less interpretable",
                "hyperparams": "n_estimators, max_depth, min_samples_split, max_features",
                "sklearn_class": "sklearn.ensemble.RandomForestClassifier / RandomForestRegressor",
            },
            {
                "name": "XGBoost",
                "type": "classification/regression",
                "best_for": "Structured/tabular data competitions; gradient-boosted trees with regularization",
                "pros_cons": "Pros: State-of-the-art on tabular data, handles missing values, fast. Cons: Many hyperparameters, prone to overfitting",
                "hyperparams": "n_estimators, learning_rate, max_depth, subsample, colsample_bytree, reg_alpha, reg_lambda",
                "sklearn_class": "xgboost.XGBClassifier / XGBRegressor",
            },
            {
                "name": "SVM",
                "type": "classification",
                "best_for": "High-dimensional spaces, text classification, small-to-medium datasets",
                "pros_cons": "Pros: Effective in high dimensions, kernel trick for non-linearity. Cons: Slow on large datasets, sensitive to feature scaling",
                "hyperparams": "C, kernel (linear/rbf/poly), gamma, degree",
                "sklearn_class": "sklearn.svm.SVC",
            },
            {
                "name": "KNN",
                "type": "classification/regression",
                "best_for": "Small datasets, recommendation systems, anomaly detection",
                "pros_cons": "Pros: Simple, non-parametric, no training phase. Cons: Slow at inference, sensitive to irrelevant features and scale",
                "hyperparams": "n_neighbors, weights (uniform/distance), metric",
                "sklearn_class": "sklearn.neighbors.KNeighborsClassifier / KNeighborsRegressor",
            },
            {
                "name": "Linear Regression",
                "type": "regression",
                "best_for": "Predicting continuous outcomes with linear relationships; interpretable baseline",
                "pros_cons": "Pros: Simple, fast, interpretable. Cons: Assumes linearity, sensitive to outliers, multicollinearity issues",
                "hyperparams": "fit_intercept, normalize (deprecated)",
                "sklearn_class": "sklearn.linear_model.LinearRegression",
            },
            {
                "name": "Ridge Regression",
                "type": "regression",
                "best_for": "Linear regression with multicollinearity; L2 regularization prevents overfitting",
                "pros_cons": "Pros: Reduces overfitting, handles correlated predictors. Cons: Does not perform feature selection",
                "hyperparams": "alpha (regularization strength), fit_intercept, solver",
                "sklearn_class": "sklearn.linear_model.Ridge",
            },
            {
                "name": "Lasso Regression",
                "type": "regression",
                "best_for": "Feature selection via L1 regularization; sparse models",
                "pros_cons": "Pros: Automatic feature selection, produces sparse models. Cons: Can arbitrarily select one feature from correlated group",
                "hyperparams": "alpha, fit_intercept, max_iter",
                "sklearn_class": "sklearn.linear_model.Lasso",
            },
            {
                "name": "SVR",
                "type": "regression",
                "best_for": "Non-linear regression with kernel trick; robust to outliers with epsilon-insensitive loss",
                "pros_cons": "Pros: Effective in high dimensions, kernel trick. Cons: Slow on large datasets, requires feature scaling",
                "hyperparams": "C, epsilon, kernel, gamma",
                "sklearn_class": "sklearn.svm.SVR",
            },
            {
                "name": "Gradient Boosting",
                "type": "classification/regression",
                "best_for": "Tabular data where accuracy matters; sequential ensemble of weak learners",
                "pros_cons": "Pros: Often best accuracy on tabular data. Cons: Slower training, many hyperparameters, prone to overfitting",
                "hyperparams": "n_estimators, learning_rate, max_depth, subsample, min_samples_split",
                "sklearn_class": "sklearn.ensemble.GradientBoostingClassifier / GradientBoostingRegressor",
            },
            {
                "name": "K-Means",
                "type": "clustering",
                "best_for": "Partitioning data into k spherical clusters; customer segmentation",
                "pros_cons": "Pros: Simple, scalable, fast. Cons: Requires k upfront, assumes spherical clusters, sensitive to outliers",
                "hyperparams": "n_clusters, init (k-means++/random), max_iter, n_init",
                "sklearn_class": "sklearn.cluster.KMeans",
            },
            {
                "name": "DBSCAN",
                "type": "clustering",
                "best_for": "Arbitrary-shape clusters; identifying outliers/noise in spatial data",
                "pros_cons": "Pros: No k needed, finds arbitrary shapes, identifies outliers. Cons: Struggles with varying density, sensitive to eps",
                "hyperparams": "eps (neighborhood radius), min_samples",
                "sklearn_class": "sklearn.cluster.DBSCAN",
            },
            {
                "name": "Hierarchical Clustering",
                "type": "clustering",
                "best_for": "Producing a dendrogram of cluster hierarchy; biology/gene expression",
                "pros_cons": "Pros: No k needed, dendrogram visualization. Cons: O(n²) complexity, sensitive to noise",
                "hyperparams": "n_clusters, linkage (ward/complete/average/single), affinity",
                "sklearn_class": "sklearn.cluster.AgglomerativeClustering",
            },
            {
                "name": "Decision Tree",
                "type": "classification/regression",
                "best_for": "Interpretable rule-based decisions; feature interaction detection",
                "pros_cons": "Pros: Highly interpretable, handles mixed types. Cons: Prone to overfitting, unstable",
                "hyperparams": "max_depth, min_samples_split, min_samples_leaf, criterion",
                "sklearn_class": "sklearn.tree.DecisionTreeClassifier / DecisionTreeRegressor",
            },
            {
                "name": "AdaBoost",
                "type": "classification/regression",
                "best_for": "Boosting weak classifiers, especially decision stumps",
                "pros_cons": "Pros: Simple, interpretable boosting. Cons: Sensitive to noise and outliers",
                "hyperparams": "n_estimators, learning_rate, base_estimator",
                "sklearn_class": "sklearn.ensemble.AdaBoostClassifier / AdaBoostRegressor",
            },
            {
                "name": "Naive Bayes",
                "type": "classification",
                "best_for": "Text classification, spam filtering, real-time prediction",
                "pros_cons": "Pros: Very fast, works well on small data, handles high dimensions. Cons: Assumes feature independence",
                "hyperparams": "var_smoothing (GaussianNB), alpha (MultinomialNB)",
                "sklearn_class": "sklearn.naive_bayes.GaussianNB / MultinomialNB",
            },
            {
                "name": "PCA",
                "type": "dimensionality_reduction",
                "best_for": "Reducing dimensionality before modeling; visualization of high-dimensional data",
                "pros_cons": "Pros: Reduces overfitting, speeds up training. Cons: Components less interpretable, assumes linearity",
                "hyperparams": "n_components, svd_solver, whiten",
                "sklearn_class": "sklearn.decomposition.PCA",
            },
            {
                "name": "Isolation Forest",
                "type": "anomaly_detection",
                "best_for": "Unsupervised anomaly/outlier detection in high-dimensional data",
                "pros_cons": "Pros: Scales well, no need for labeled anomalies. Cons: May struggle with local outliers",
                "hyperparams": "n_estimators, contamination, max_samples, max_features",
                "sklearn_class": "sklearn.ensemble.IsolationForest",
            },
            {
                "name": "ElasticNet",
                "type": "regression",
                "best_for": "Combines L1 and L2 regularization; correlated features with feature selection",
                "pros_cons": "Pros: Balances Ridge and Lasso, handles correlated features. Cons: Two regularization params to tune",
                "hyperparams": "alpha, l1_ratio, fit_intercept, max_iter",
                "sklearn_class": "sklearn.linear_model.ElasticNet",
            },
            {
                "name": "Gaussian Mixture Model",
                "type": "clustering",
                "best_for": "Soft clustering with probabilistic assignments; density estimation",
                "pros_cons": "Pros: Soft assignments, handles elliptical clusters. Cons: Requires k, sensitive to initialization",
                "hyperparams": "n_components, covariance_type, max_iter, init_params",
                "sklearn_class": "sklearn.mixture.GaussianMixture",
            },
        ]

        documents = []
        for algo in ml_algorithms:
            text = (
                f"Algorithm: {algo['name']}\n"
                f"Type: {algo['type']}\n"
                f"Best for: {algo['best_for']}\n"
                f"ProsCons: {algo['pros_cons']}\n"
                f"Hyperparams: {algo['hyperparams']}\n"
                f"Scikit-learn class: {algo['sklearn_class']}"
            )
            metadata = {
                "source": "ml_knowledge",
                "type": "ml_algorithm",
                "algorithm": algo["name"],
            }
            documents.append(Document(page_content=text, metadata=metadata))

        ml_vectorstore = Chroma(
            client=self.client,
            collection_name="ml_knowledge",
            embedding_function=self.embeddings,
        )

        # Skip indexing if already populated
        try:
            coll = self.client.get_collection("ml_knowledge")
            if coll.count() >= len(ml_algorithms):
                return coll.count()
        except Exception:
            pass

        self._add_documents_safely(ml_vectorstore, documents, batch_size=4, delay=1.2)
        return len(documents)

    # ------------------------------------------------------------------
    # Method 5: search
    # ------------------------------------------------------------------
    def search(self, query: str, k: int = 5, filter_dict: dict = None) -> List[Document]:
        """Search the main vectorstore using similarity search."""
        return self.vectorstore.similarity_search(query, k=k, filter=filter_dict)

    # ------------------------------------------------------------------
    # Method 6: search_ml_knowledge
    # ------------------------------------------------------------------
    def search_ml_knowledge(self, query: str, k: int = 3) -> List[Document]:
        """Search the ml_knowledge Chroma collection."""
        ml_vectorstore = Chroma(
            client=self.client,
            collection_name="ml_knowledge",
            embedding_function=self.embeddings,
        )
        return ml_vectorstore.similarity_search(query, k=k)

    # ------------------------------------------------------------------
    # Method 7: get_embedding_vectors
    # ------------------------------------------------------------------
    def get_embedding_vectors(self, texts: List[str], batch_size: int = 5) -> List[List[float]]:
        """Return raw embedding vectors for a list of texts in rate-limit safe batches."""
        all_vectors = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            max_retries = 3
            for attempt in range(max_retries):
                try:
                    vecs = self.embeddings.embed_documents(batch)
                    all_vectors.extend(vecs)
                    if i + batch_size < len(texts):
                        time.sleep(1.0)
                    break
                except Exception as e:
                    err_str = str(e)
                    if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str or "quota" in err_str.lower():
                        if attempt < max_retries - 1:
                            time.sleep(20)
                        else:
                            raise e
                    else:
                        raise e
        return all_vectors

    # ------------------------------------------------------------------
    # Method 8: get_collection_stats
    # ------------------------------------------------------------------
    def get_collection_stats(self) -> dict:
        """Return statistics about the current collection."""
        collection = self.client.get_collection(self.collection_name)
        return {
            "total_documents": collection.count(),
            "collection_name": self.collection_name,
            "persist_dir": self.persist_dir,
        }

    # ------------------------------------------------------------------
    # Method 9: clear_collection
    # ------------------------------------------------------------------
    def clear_collection(self) -> None:
        """Delete and recreate the collection, resetting the vectorstore."""
        self.client.delete_collection(self.collection_name)
        self.vectorstore = Chroma(
            client=self.client,
            collection_name=self.collection_name,
            embedding_function=self.embeddings,
        )
