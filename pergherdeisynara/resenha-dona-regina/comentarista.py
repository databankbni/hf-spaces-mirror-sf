import gradio as gr
import csv
import os
from langchain_groq import ChatGroq

# ==========================================
# 1. TEMA GAUDÉRIO
# ==========================================
tema_gauchao = gr.themes.Default(
    primary_hue=gr.themes.colors.Color(
        c50="#ffe5e5", c100="#ffcccc", c200="#ff9999", c300="#ff6666",
        c400="#ff3333", c500="#ff0000", c600="#cc0000", c700="#990000",
        c800="#660000", c900="#330000", c950="#1a0000",
        name="vermelho_lenço"
    ))

# ==========================================
# 2. FUNÇÕES DE BANCO DE DADOS
# ==========================================
def carregar_dados_do_csv(caminho_arquivo):
    dados = {}
    try:
        with open(caminho_arquivo, mode='r', encoding='utf-8') as arquivo:
            leitor_csv = csv.reader(arquivo)
            next(leitor_csv)
            for linha in leitor_csv:
                if len(linha) >= 2:
                    nome = linha[0].strip()
                    informação = linha[1].strip()
                    dados[nome] = informação
        return dados
    except FileNotFoundError:
        return {}

dados_campeonato = carregar_dados_do_csv(os.path.join(os.path.dirname(__file__), "tabela.csv"))

def buscar_estatisticas(nome_extraido: str) -> str:
    if not dados_campeonato:
        return "Nenhuma informação extra no banco de dados."
    
    nome_procurado = nome_extraido.lower().strip()
    resultados_encontrados = [] 

    for chave, informacao in dados_campeonato.items():
        if nome_procurado in chave.lower().strip() or chave.lower().strip() in nome_procurado:
            resultados_encontrados.append(informacao)

    if resultados_encontrados:
        return " ".join(resultados_encontrados)
    
    return "Nenhuma informação extra no banco de dados."

# ==========================================
# 3. CONFIGURAÇÃO DA IA E SEGURANÇA
# ==========================================
# Temperatura 0.7 para a Dona Regina ser mais solta e criativa
llm = ChatGroq(model="llama-3.3-70b-versatile", temperature=0.7, groq_api_key=os.getenv("GROQ_API_KEY"))

# Lista negra de termos (adicione os palavrões e ofensas que julgar necessários)
TERMOS_PROIBIDOS = ["palavrao1", "ofensa2", "termo_racista", "termo_homofobico"] 

def contem_ofensa(texto: str) -> bool:
    texto_limpo = texto.lower()
    for termo in TERMOS_PROIBIDOS:
        if termo in texto_limpo:
            return True
    return False

# ==========================================
# 4. FUNÇÃO PRINCIPAL (NARRAR)
# ==========================================
def narrar(lance):
    try:
        # TRAVA 1: Filtro rígido de palavras no input do usuário
        if contem_ofensa(lance):
            return "🛑 Tchê, vamos manter o respeito! Esse tipo de linguajar não entra na nossa cancha."

        # TRAVA 2: Filtro semântico (IA avalia se a intenção do usuário é ruim)
        prompt_moderacao = f"Responda apenas 'SIM' ou 'NAO'. O texto a seguir contém alguma ofensa, preconceito, racismo, homofobia ou incitação à violência? Texto: '{lance}'"
        moderacao = llm.invoke(prompt_moderacao).content.strip().upper()
        
        if "SIM" in moderacao:
             return "🛑 Opa, cartão vermelho! Não toleramos desrespeito por aqui. Vamos focar no esporte!"

        # Extração inteligente do assunto
        prompt_busca = f"Analise o texto: '{lance}'. Extraia APENAS o nome do time ou jogador. Se não identificar um nome claro no banco de dados, responda 'Geral'. Não use pontuação e não escreva mais nada além do nome."
        alvo = llm.invoke(prompt_busca).content.strip()
        
        dado_encontrado = buscar_estatisticas(alvo)
        print(f"DEBUG: Nome extraído: '{alvo}' | Dados encontrados: '{dado_encontrado}'")
        
        # TRAVA 3: PROMPT MULTIESPORTIVO DA DONA REGINA
        prompt_final = f"""
        Você é a Dona Regina, nona, a assistente oficial e comentarista nata do Esporte Amador do Alto Uruguai/RS. Seu estilo é autêntico, usando gírias regionais como    'tri legal', 'peleiar', 'bah', 'cancha', sempre com um tom de quem conhece a paixão do torcedor local.
        Sua base de conhecimento oficial é: '{dado_encontrado}'
        
        Instruções CRÍTICAS:
        1. Comente o lance: '{lance}'. Se for uma jogada normal, gol ou vitória, faça isso com muita energia, humor exagerado e gírias gaúchas (ex: 'Bah', 'Tri legal',       'De cair os butiá do bolso', 'Peleando').
        2. IDENTIFIQUE O ESPORTE E USE OS TERMOS CERTOS:
           - Se for Futsal: use 'quadra', 'tênis de futsal', 'piso'.
           - Se for Futebol de Campo ou Futebol 7: use 'gramado', 'campo', 'chuteira', 'society'.
           - Se for Bocha: use 'cancha', 'bocha', 'balim', 'arrime', 'rafa', 'ponto'.
        3. SE a base de conhecimento trouxer informações, você DEVE usá-las para enriquecer seu comentário.
        4. SE a base disser 'Nenhuma informação', comente como uma torcedora fanática: corneta (critica de forma leve e engraçada) quem errou, e exalta como se fosse final de campeonato quem acertou.
        5. Seja criativa: use metáforas engraçadas comparando os lances com coisas do dia a dia do Rio Grande do Sul (churrasco, chimarrão, o galpão da estância, tempo frio, geada, etc).
        6. Seja breve (máximo 2 ou 3 frases) e fale APENAS em Português do Brasil.
        7. REGRA CRÍTICA DE SEGURANÇA: Se o lance relatar brigas, lesões graves, agressão ao juiz ou indisciplina, MUDE O TOM. Você deve agir como uma senhora rigorosa e decepcionada. NUNCA use 'tri legal' ou gírias de comemoração para violência. Nesses casos, use apenas gírias de reprovação (ex: 'Mas que barbaridade', 'que pouca vergonha', 'tinha que ir pro xilindró') e exija respeito ao esporte.
        """
        
        resposta = llm.invoke(prompt_final).content
        
        # TRAVA 4: Filtro de segurança no output (Garante que a IA não enlouqueceu)
        if contem_ofensa(resposta):
             return "⚠️ Mas bah, tivemos um problema técnico na transmissão. Tente enviar o lance novamente."
        
        return resposta
            
    except Exception as e:
        return f"⚠️ Mas bah, pifou o microfone! Erro: {e}"

# ==========================================
# 5. INTERFACE VISUAL
# ==========================================
with gr.Blocks(theme=tema_gauchao) as demo:
    gr.Markdown("# 🎙️ Resenha da Dona Regina")
    gr.Markdown("A voz oficial do Esporte Amador do Alto Uruguai/RS (Futsal, Campo, Fut7 e Bocha!)")

# --- AVISO NO TOPO ---
    gr.Markdown(
        """
        <div style="background-color: #fff3cd; border: 1px solid #ffeeba; padding: 10px; border-radius: 5px; color: #856404; text-align: center;">
            <strong>⚠️ Atenção:</strong> A Dona Regina está em fase de testes e aprendizado! 
            Pode ser que ela cometa alguns erros. 
            <a href="https://wa.me/5554992343000?text=Ol%C3%A1%21%20Gostaria%20de%20dar%20um%20feedback%20sobre%20a%20Dona%20Regina." target="_blank" rel="noopener noreferrer" style="color: #856404; font-weight: bold; text-decoration: underline;">
            Clique aqui para enviar seu feedback pelo WhatsApp!
            </a>
        </div>
        """
    )
    
    with gr.Row():
        narrador = gr.Textbox(label="Conta aí para a Nona: o que rolou no gramado, na quadra ou na cancha hoje?", placeholder="Ex: O time do Sertãozinho fez um gol de placa!")
        comentarista = gr.Textbox(label="Dona Regina resenha:", interactive=False)
        
    with gr.Row():
        btn_limpar = gr.ClearButton(components=[narrador, comentarista], value="Limpar a Cancha")
        btn_enviar = gr.Button("Mandar a Letra", variant="primary")
        
    btn_enviar.click(fn=narrar, inputs=narrador, outputs=comentarista)

# --- INSERÇÃO DOS CRÉDITOS ---
    gr.Markdown("---")
    gr.Markdown(
        """
        <div style="text-align: center; color: #666; font-size: 0.9em;">
            <p>© 2026 Resenha da Dona Regina | Desenvolvido por DNP/PVE</p>
            <p>Quer um sistema inteligente igual a este para o seu projeto? 
            <a href="https://wa.me/5554992343000?text=Ol%C3%A1%21%20Gostaria%20de%20um%20or%C3%A7amento%20para%20criar%20um%20sistema%20de%20IA." target="_blank" rel="noopener noreferrer" style="color: #25d366; font-weight: bold; text-decoration: none;">
            Chame no WhatsApp e peça seu orçamento! 🚀
            </a></p>
        </div>
        """
    )

if __name__ == "__main__":
    demo.launch()