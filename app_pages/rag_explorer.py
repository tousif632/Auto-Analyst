import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
import json
from rag_integration import RAGIntegration
from llm_integration import LLMIntegration


def render():
    st.header("🧠 RAG Explorer")
    st.markdown(
        "Explore how your data is embedded, stored in vectors, and retrieved for AI-powered answers."
    )

    tab1, tab2, tab3, tab4 = st.tabs(
        ["🗄️ Vector Store", "📊 Embedding Visualizer", "💬 Chat with Dataset", "🤖 Smart Model Advisor"]
    )

    # ------------------------------------------------------------------ #
    # Tab 1 — Vector Store
    # ------------------------------------------------------------------ #
    with tab1:
        with st.expander("How RAG Works", expanded=False):
            st.markdown(
                """
### How RAG (Retrieval-Augmented Generation) Works

1. **Chunking**: Your data (CSV rows, MongoDB docs, Redis keys) is split into small text chunks
2. **Embedding**: Each chunk is converted to a vector (list of 3072 numbers) using Google's gemini-embedding-001 model
3. **Storage**: Vectors are stored in ChromaDB (a local vector database) in the `vector_store/` folder
4. **Retrieval**: When you ask a question, it's also embedded and the most similar vectors are found
5. **Generation**: The retrieved chunks + your question are sent to Gemini to generate a grounded answer
"""
            )

        # Pipeline visualization
        st.markdown("#### 🔄 RAG Pipeline")
        cols = st.columns(6)
        steps = [
            ("📄", "Your Data", "CSV / MongoDB / Redis"),
            ("✂️", "Chunking", "Split into ~30-row pieces"),
            ("🔢", "Embedding", "3072-dim vectors via Gemini"),
            ("🗄️", "ChromaDB", "Stored in vector_store/"),
            ("🔍", "Retrieval", "Top-k similar chunks"),
            ("🤖", "LLM Answer", "Grounded response"),
        ]
        for col, (icon, title, desc) in zip(cols, steps):
            col.metric(icon + " " + title, desc)

        st.divider()

        # Index section
        st.markdown("#### 📥 Index Data into Vector Store")

        df_available = "cleaned_data" in st.session_state or "processed_data" in st.session_state

        if df_available:
            df = st.session_state.get("cleaned_data", st.session_state.get("processed_data"))
            st.info(f"Dataset ready: **{df.shape[0]} rows × {df.shape[1]} columns**")

            if st.button("📥 Index Current Dataset", key="index_dataset_btn"):
                with st.spinner("Indexing dataset into ChromaDB…"):
                    try:
                        rag = RAGIntegration("dataset_rag")
                        n_docs = rag.index_dataframe(df, source_name="uploaded_dataset")
                        st.session_state["rag_dataset"] = rag
                        st.success(f"✅ Indexed **{n_docs}** document chunks into ChromaDB.")
                    except Exception as e:
                        st.error(f"Indexing failed: {e}")
        else:
            st.info("Upload and clean a dataset to enable indexing.")

        # Collection stats
        if "rag_dataset" in st.session_state:
            st.markdown("#### 📊 Collection Stats")
            try:
                stats = st.session_state["rag_dataset"].get_collection_stats()
                st.json(stats)
            except Exception as e:
                st.warning(f"Could not load stats: {e}")

            if st.button("🗑️ Clear Vector Store", key="clear_vs_btn"):
                try:
                    st.session_state["rag_dataset"].clear_collection()
                    del st.session_state["rag_dataset"]
                    st.success("Vector store cleared.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Clear failed: {e}")

    # ------------------------------------------------------------------ #
    # Tab 2 — Embedding Visualizer
    # ------------------------------------------------------------------ #
    with tab2:
        st.markdown(
            "See your data as vectors! We embed sample texts and reduce to 2D using PCA for visualization."
        )

        df_available = "cleaned_data" in st.session_state or "processed_data" in st.session_state

        if df_available:
            df = st.session_state.get("cleaned_data", st.session_state.get("processed_data"))

            n_rows = st.slider(
                "Number of rows to visualize (max 50)",
                min_value=5,
                max_value=min(50, len(df)),
                value=min(20, len(df)),
                key="viz_n_rows",
            )

            if st.button("🔢 Generate Embeddings & Visualize", key="gen_embed_btn"):
                try:
                    rag = RAGIntegration("viz_rag")
                    sample_df = df.sample(min(n_rows, len(df)))
                    texts = [f"Row {i}: {row.to_dict()}" for i, row in sample_df.iterrows()]

                    with st.spinner("Generating embeddings via Google gemini-embedding-001…"):
                        vectors = rag.get_embedding_vectors(texts)

                    # PCA via numpy SVD
                    vectors_array = np.array(vectors)
                    centered = vectors_array - vectors_array.mean(axis=0)
                    U, S, Vt = np.linalg.svd(centered, full_matrices=False)
                    coords_2d = U[:, :2] * S[:2]

                    st.session_state["embedding_coords"] = coords_2d
                    st.session_state["embedding_texts"] = texts
                    st.session_state["embedding_df_sample"] = sample_df
                    st.session_state["raw_embedding_vectors"] = vectors
                    st.session_state["_viz_rag"] = rag

                    st.success("Embeddings generated!")
                    st.rerun()
                except Exception as e:
                    st.error(f"Embedding generation failed: {e}")

            if "embedding_coords" in st.session_state:
                coords = st.session_state["embedding_coords"]
                sample_df = st.session_state["embedding_df_sample"]

                plot_df = pd.DataFrame(
                    {
                        "PC1": coords[:, 0],
                        "PC2": coords[:, 1],
                        "Row": [f"Row {i}" for i in sample_df.index],
                    }
                )

                target_col = st.session_state.get("target_column")
                if target_col and target_col in sample_df.columns:
                    plot_df["Label"] = sample_df[target_col].astype(str).values
                    fig = px.scatter(
                        plot_df,
                        x="PC1",
                        y="PC2",
                        color="Label",
                        hover_name="Row",
                        title="📊 Data Embeddings in 2D Space (PCA)",
                        labels={
                            "PC1": "Principal Component 1",
                            "PC2": "Principal Component 2",
                        },
                    )
                else:
                    fig = px.scatter(
                        plot_df,
                        x="PC1",
                        y="PC2",
                        hover_name="Row",
                        title="📊 Data Embeddings in 2D Space (PCA)",
                    )

                fig.update_traces(marker=dict(size=10, opacity=0.7))
                fig.update_layout(height=500)
                st.plotly_chart(fig, use_container_width=True)

                # Similarity search demo
                st.markdown("#### 🔍 Similarity Search Demo")
                search_query = st.text_input(
                    "Enter a sample query to see which data points are most similar:",
                    key="sim_search_query",
                )

                if search_query:
                    try:
                        rag = st.session_state.get("_viz_rag", RAGIntegration("viz_rag"))
                        query_vec = np.array(rag.get_embedding_vectors([search_query])[0])
                        vecs = np.array(st.session_state.get("raw_embedding_vectors", []))
                        if len(vecs):
                            norms = np.linalg.norm(vecs, axis=1) * np.linalg.norm(query_vec)
                            sims = np.dot(vecs, query_vec) / (norms + 1e-8)
                            top_idx = np.argsort(sims)[::-1][:5]
                            sim_df = pd.DataFrame(
                                {
                                    "Data Row": [
                                        f"Row {st.session_state['embedding_df_sample'].index[i]}"
                                        for i in top_idx
                                    ],
                                    "Similarity Score": [float(sims[i]) for i in top_idx],
                                }
                            )
                            st.bar_chart(sim_df.set_index("Data Row"))
                        else:
                            st.info("Generate embeddings first.")
                    except Exception as e:
                        st.error(f"Search failed: {e}")

                # Embedding dimension info expander
                with st.expander("📐 Embedding Dimension Info"):
                    st.markdown(
                        "Each row of your data is converted to a **3072-dimensional vector** "
                        "by Google's gemini-embedding-001 model."
                    )
                    vectors = st.session_state.get("raw_embedding_vectors", [])
                    if vectors:
                        first_vec = vectors[0]
                        vec_df = pd.DataFrame(
                            {
                                "Dimension": range(len(first_vec)),
                                "Value": first_vec,
                            }
                        )
                        fig2 = px.line(
                            vec_df,
                            x="Dimension",
                            y="Value",
                            title=f"Embedding Vector for Row 0 ({len(first_vec)} dimensions)",
                        )
                        st.plotly_chart(fig2, use_container_width=True)
        else:
            st.info("Please upload and clean a dataset first to visualize embeddings.")

    # ------------------------------------------------------------------ #
    # Tab 3 — Chat with Dataset
    # ------------------------------------------------------------------ #
    with tab3:
        st.markdown(
            "Ask questions about your uploaded dataset using RAG. "
            "The AI retrieves only the relevant rows to answer."
        )

        df_available = "cleaned_data" in st.session_state or "processed_data" in st.session_state

        if df_available:
            df = st.session_state.get("cleaned_data", st.session_state.get("processed_data"))

            # Initialize chat history
            if "rag_chat_history" not in st.session_state:
                st.session_state["rag_chat_history"] = []

            # Auto-index dataset if not yet done
            if "rag_dataset" not in st.session_state:
                with st.spinner("Indexing dataset for chat…"):
                    try:
                        rag = RAGIntegration("dataset_rag")
                        rag.index_dataframe(df, source_name="chat_dataset")
                        st.session_state["rag_dataset"] = rag
                    except Exception as e:
                        st.error(f"Auto-indexing failed: {e}")

            # Render existing chat messages
            for msg in st.session_state["rag_chat_history"]:
                with st.chat_message(msg["role"]):
                    st.markdown(msg["content"])

            # Chat input
            user_input = st.chat_input("Ask anything about your data…")

            if user_input:
                st.session_state["rag_chat_history"].append(
                    {"role": "user", "content": user_input}
                )

                rag = st.session_state.get("rag_dataset")
                chat_history = st.session_state["rag_chat_history"][:-1]  # exclude current

                try:
                    llm = LLMIntegration()
                    response = llm.chat_with_dataset_rag(
                        user_query=user_input,
                        df=df,
                        rag=rag,
                        chat_history=chat_history,
                    )
                except Exception as e:
                    response = f"⚠️ Error: {e}"

                st.session_state["rag_chat_history"].append(
                    {"role": "assistant", "content": response}
                )
                st.rerun()

            # Clear chat button
            if st.session_state.get("rag_chat_history"):
                if st.button("🗑️ Clear Chat", key="clear_chat_btn"):
                    st.session_state["rag_chat_history"] = []
                    st.rerun()
        else:
            st.info("Upload a dataset in Data Cleaning first.")

    # ------------------------------------------------------------------ #
    # Tab 4 — Smart Model Advisor
    # ------------------------------------------------------------------ #
    with tab4:
        st.markdown("Get ML model recommendations grounded in our knowledge base of algorithms.")

        # Knowledge base init
        st.markdown("#### 📚 Knowledge Base Status")

        if "rag_ml" in st.session_state:
            st.success("✅ ML Knowledge Base is initialized and ready.")
        else:
            st.info("Click the button below to initialize the ML knowledge base.")

        if st.button("Initialize ML Knowledge Base", key="init_kb_btn"):
            with st.spinner("Building ML knowledge base…"):
                try:
                    rag_ml = RAGIntegration("ml_knowledge")
                    n_docs = rag_ml.index_ml_knowledge()
                    st.session_state["rag_ml"] = rag_ml
                    st.success(f"✅ Knowledge base ready with **{n_docs}** algorithm documents.")
                except Exception as e:
                    st.error(f"Knowledge base init failed: {e}")

        df_available = "cleaned_data" in st.session_state or "processed_data" in st.session_state

        if df_available:
            df = st.session_state.get("cleaned_data", st.session_state.get("processed_data"))

            st.divider()
            st.markdown("#### 📋 Dataset Summary")

            col_a, col_b, col_c = st.columns(3)
            col_a.metric("Rows", df.shape[0])
            col_b.metric("Columns", df.shape[1])
            numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
            col_c.metric("Numeric Features", len(numeric_cols))

            dataset_info = {
                "shape": df.shape,
                "columns": df.columns.tolist(),
                "dtypes": {col: str(dtype) for col, dtype in df.dtypes.items()},
                "numeric_columns": numeric_cols,
                "sample_stats": df.describe().to_dict() if numeric_cols else {},
                "missing_values": df.isnull().sum().to_dict(),
            }

            task_type = st.selectbox(
                "Select Task Type",
                ["classification", "regression", "clustering"],
                key="task_type_selector",
            )

            suggest_disabled = "rag_ml" not in st.session_state
            if suggest_disabled:
                st.warning("Initialize the ML Knowledge Base first.")

            if st.button(
                "🧠 Get RAG-Powered Model Suggestions",
                key="suggest_btn",
                disabled=suggest_disabled,
            ):
                with st.spinner("Consulting the knowledge base and Gemini…"):
                    try:
                        rag_ml = st.session_state["rag_ml"]
                        llm = LLMIntegration()
                        suggestions = llm.suggest_models_with_rag(
                            dataset_info=dataset_info,
                            task_type=task_type,
                            rag=rag_ml,
                        )
                        st.success(suggestions)
                    except Exception as e:
                        st.error(f"Model suggestion failed: {e}")

            # What's in the knowledge base?
            with st.expander("What's in the Knowledge Base?"):
                algorithms = [
                    {"Algorithm": "Logistic Regression", "Type": "Classification"},
                    {"Algorithm": "Random Forest", "Type": "Classification / Regression"},
                    {"Algorithm": "XGBoost", "Type": "Classification / Regression"},
                    {"Algorithm": "SVM", "Type": "Classification / Regression"},
                    {"Algorithm": "KNN", "Type": "Classification / Regression"},
                    {"Algorithm": "Linear Regression", "Type": "Regression"},
                    {"Algorithm": "Ridge Regression", "Type": "Regression"},
                    {"Algorithm": "Lasso Regression", "Type": "Regression"},
                    {"Algorithm": "SVR", "Type": "Regression"},
                    {"Algorithm": "Gradient Boosting", "Type": "Classification / Regression"},
                    {"Algorithm": "K-Means", "Type": "Clustering"},
                    {"Algorithm": "DBSCAN", "Type": "Clustering"},
                    {"Algorithm": "Hierarchical Clustering", "Type": "Clustering"},
                ]
                st.dataframe(pd.DataFrame(algorithms), use_container_width=True)
        else:
            st.info("Upload a dataset in Data Cleaning to get model suggestions.")
