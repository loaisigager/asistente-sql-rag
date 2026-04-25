import os
from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(project_root, ".env"))

DEFAULT_MODEL = "qwen3-coder-next:cloud"  # Default cloud model
MEMORY_K = 3  # Ventana de las últimas 3 interacciones (usuario + asistente)


class LangChainChat:
    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        api_key: str | None = None,
        memory_k: int = MEMORY_K,
    ):
        self.model = model
        self.memory_k = memory_k

        # Check if using Ollama (local or cloud)
        self.use_ollama = model.startswith("ollama://") or ":" in model

        # Check if using Ollama cloud
        self.use_ollama_cloud = model.endswith(":cloud")

        if self.use_ollama:
            # Extract model name if using ollama:// prefix
            if model.startswith("ollama://"):
                self.ollama_model = model.replace("ollama://", "")
            else:
                self.ollama_model = model

            print(
                f"🔹 LangChainChat: Inicializando con Ollama modelo {self.ollama_model}"
            )

            if self.use_ollama_cloud:
                # Ollama cloud models are proxied through local Ollama
                print(f"☁️ Usando Ollama Cloud (modelo: {self.ollama_model})")
                try:
                    from langchain_ollama import ChatOllama

                    self.llm = ChatOllama(
                        model=self.ollama_model,
                        temperature=0.1,
                    )
                    print(
                        "✅ LangChainChat: ChatOllama Cloud inicializado correctamente"
                    )
                except ImportError:
                    try:
                        from langchain_community.chat_models import ChatOllama

                        self.llm = ChatOllama(
                            model=self.ollama_model,
                            temperature=0.1,
                        )
                        print(
                            "✅ LangChainChat: ChatOllama Cloud (community) inicializado correctamente"
                        )
                    except ImportError:
                        raise ImportError(
                            "langchain_ollama no está instalado. Ejecuta: pip install langchain-ollama"
                        )
            else:
                # Local Ollama
                try:
                    from langchain_ollama import ChatOllama

                    self.llm = ChatOllama(
                        model=self.ollama_model,
                        temperature=0.1,
                    )
                    print(
                        "✅ LangChainChat: ChatOllama local inicializado correctamente"
                    )
                except ImportError:
                    # Fallback to langchain-community
                    try:
                        from langchain_community.chat_models import ChatOllama

                        self.llm = ChatOllama(
                            model=self.ollama_model,
                            temperature=0.1,
                        )
                        print(
                            "✅ LangChainChat: ChatOllama (community) inicializado correctamente"
                        )
                    except ImportError:
                        raise ImportError(
                            "langchain_ollama no está instalado. Ejecuta: pip install langchain-ollama"
                        )
        else:
            # Using Google Gemini
            from langchain_google_genai import ChatGoogleGenerativeAI

            self.api_key = api_key or os.environ.get("GOOGLE_API_KEY")

            if not self.api_key:
                raise ValueError(
                    "Se requiere API key de Google. Configurá GOOGLE_API_KEY en .env"
                )

            print(f"🔹 LangChainChat: Inicializando con Gemini modelo {self.model}")

            self.llm = ChatGoogleGenerativeAI(
                model=self.model,
                google_api_key=self.api_key,
                temperature=0.1,
                timeout=60,
            )
            print("✅ LangChainChat: LLM inicializado correctamente")

        # Store chat history manually
        self.chat_history: list[HumanMessage | AIMessage] = []

        print(f"🔹 Chat history initialized with capacity: {memory_k}")

    def chat(self, user_input: str) -> str:
        try:
            print(
                f"🔹 chat() received input type: {type(user_input)}, value: {user_input[:50]}..."
            )

            # Build messages list with history context (sliding window)
            messages = []

            # Add system message
            messages.append(
                SystemMessage(
                    content="Eres un asistente útil y amigable. Responde en español de manera clara y concisa."
                )
            )

            # Add recent history using sliding window (last MEMORY_K pairs = last MEMORY_K*2 messages)
            # Each interaction = 2 messages (HumanMessage + AIMessage)
            window_size = self.memory_k * 2  # 3 interacciones = 6 mensajes
            recent_history = self.chat_history[-window_size:]
            messages.extend(recent_history)

            # Add current user message
            messages.append(HumanMessage(content=user_input))

            print(
                f"🔹 Sending {len(messages)} messages to LLM (system + {len(recent_history)} history + current)"
            )

            # Invoke the LLM with the messages
            response = self.llm.invoke(messages)
            print(f"🔹 chat() response type: {type(response)}")

            # Extract content from response
            if hasattr(response, "content"):
                response_content = response.content
            elif isinstance(response, dict):
                response_content = response.get("content", str(response))
            else:
                response_content = str(response)

            # Store user message and assistant response in history
            self.chat_history.append(HumanMessage(content=user_input))
            self.chat_history.append(AIMessage(content=response_content))

            return response_content

        except Exception as e:
            print(f"❌ Error en chat: {e}")
            import traceback

            traceback.print_exc()
            raise

    def clear_history(self):
        """Clear chat history."""
        self.chat_history.clear()
        print("🔹 Chat history cleared")

    def get_history(self) -> list:
        """Get chat history as list of messages."""
        return self.chat_history

    def get_history_text(self) -> str:
        """Get chat history as formatted text."""
        history_text = ""
        for msg in self.chat_history:
            if isinstance(msg, HumanMessage):
                history_text += f"User: {msg.content}\n"
            elif isinstance(msg, AIMessage):
                history_text += f"Assistant: {msg.content}\n"
        return history_text
