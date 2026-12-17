# Teste do gestor: perguntas reais, escritas por quem usa esses dados

Este é o número principal do projeto. Todas as perguntas aqui saem da rotina de trabalho com o Censo Escolar, e nenhuma é escrita por IA.

## Como escrever

Escreva em `perguntas.txt`, **uma pergunta por linha**, do jeito que alguém da secretaria pediria: um colega, uma chefia ou uma demanda da imprensa. Tente chegar a **30–50 perguntas**.

- Pode ser informal: "quantas escolas estaduais de BH não têm quadra?".
- Misture os tipos: fáceis, comparações, rankings, percentuais e "por município".
- Não precisa saber SQL nem o nome das colunas.
- Evite perguntas que o banco não responde, como notas do IDEB, fluxo escolar ou dados de anos anteriores a 2025. Na dúvida, escreva assim mesmo; eu aviso.

## O que acontece depois

1. Dois agentes de famílias diferentes escrevem o SQL de cada pergunta, sem ver o trabalho um do outro.
2. Onde os dois resultados batem, a pergunta entra no teste.
3. Onde divergem, você decide qual leitura está certa, porque você é quem conhece o domínio.
4. O conjunto é congelado e medido **uma única vez**, no fim, depois que todos os modelos estiverem treinados. Ele não é usado para escolher nenhuma versão de modelo, e o gerador de treino descarta qualquer pergunta parecida com as daqui.
