<a id="readme-top"></a>

<div align="center">

# Automação de Ponto — Vylex

Automação local para registrar horas no calendário de entregas da Vylex usando
Playwright e macOS.

![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)
![macOS](https://img.shields.io/badge/macOS-supported-000000?logo=apple&logoColor=white)
![Playwright](https://img.shields.io/badge/Playwright-Chromium-2EAD33?logo=playwright&logoColor=white)
![ntfy](https://img.shields.io/badge/ntfy-push_notifications-338574)

</div>

<details>
  <summary>Índice</summary>
  <ol>
    <li><a href="#sobre-o-projeto">Sobre o projeto</a>
      <ul><li><a href="#tecnologias">Tecnologias</a></li></ul>
    </li>
    <li><a href="#como-começar">Como começar</a>
      <ul>
        <li><a href="#pré-requisitos">Pré-requisitos</a></li>
        <li><a href="#instalação">Instalação</a></li>
      </ul>
    </li>
    <li><a href="#uso">Uso</a></li>
    <li><a href="#roadmap">Roadmap</a></li>
    <li><a href="#contribuindo">Contribuindo</a></li>
    <li><a href="#licença">Licença</a></li>
    <li><a href="#contato">Contato</a></li>
    <li><a href="#agradecimentos">Agradecimentos</a></li>
  </ol>
</details>

## Sobre o projeto

Este projeto automatiza o preenchimento do campo **Serviços Executados** no
calendário da Vylex. Ele pode lançar 8 horas às 17:07 em dias úteis, mostrar uma
notificação após o lançamento e, ao iniciar ou retomar o Mac, perguntar se deve
preencher o último dia útil que ainda esteja zerado.

A automação usa um perfil próprio do Chrome e roda em segundo plano. Ela não
controla as janelas abertas do Chrome de trabalho. O valor já existente no dia
é preservado, e datas futuras são recusadas.

> **Privacidade:** o login é feito manualmente em um perfil separado. Senhas e
> cookies não são lidos do Chrome de trabalho nem devem ser incluídos no Git.
> O perfil local fica em `~/Library/Application Support/automacao-ponto/`.
> Confira se o lançamento de 8 horas corresponde ao seu registro real e às
> regras aplicáveis ao seu trabalho.

### Tecnologias

- [Python](https://www.python.org/)
- [Playwright para Python](https://playwright.dev/python/)
- [ntfy](https://ntfy.sh/) para enviar avisos ao celular
- Google Chrome
- `launchd` e AppleScript, integrados ao macOS, para agendamento, diálogos e notificações

### Estrutura do projeto

```text
automacao-ponto/
├── automacao_ponto/
│   ├── __init__.py
│   ├── __main__.py         # Suporte a python -m automacao_ponto
│   ├── browser.py          # Fluxos do site com Playwright
│   ├── cli.py              # Argumentos e execução do programa
│   ├── config.py           # URLs, caminhos e horários
│   ├── dates.py            # Datas úteis e validação de horas
│   ├── launch_agent.py     # Agendamento do macOS e app da Mesa
│   ├── notifications.py    # Notificações locais e ntfy
│   ├── ntfy.py             # Integração HTTP e configuração segura do ntfy
│   └── storage.py          # Leitura e gravação de JSON
├── tests/
│   ├── __init__.py
│   └── test_dates.py
├── bater_ponto.py          # Entry point mantido para compatibilidade
├── requirements.txt
└── README.md
```

<p align="right"><a href="#readme-top">Voltar ao topo</a></p>

## Como começar

### Pré-requisitos

- macOS com uma sessão de usuário iniciada;
- Python 3.9 ou superior;
- Google Chrome instalado;
- app ntfy instalado no iPhone e inscrito no tópico configurado;
- acesso ao site da Vylex.

### Instalação

Clone o repositório público e entre na pasta do projeto:

```bash
git clone https://github.com/YagoMilitao/automacao-ponto.git
cd automacao-ponto
```

Crie o ambiente Python, instale a dependência e configure a sessão:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python bater_ponto.py --setup-login
```

Na janela do Chrome aberta pelo script, faça login no site. Depois volte ao
Terminal e pressione Enter. Esse login inicial é necessário porque o perfil é
isolado; a automação não copia a sessão do seu Chrome de trabalho.

Configure o servidor e o tópico que você já acompanha no app ntfy:

```bash
python bater_ponto.py --configure-ntfy
```

Informe o servidor HTTPS (por padrão `https://ntfy.sh`), o tópico e, se necessário,
um token de acesso. O tópico e o token são digitados sem aparecer na tela e
salvos em `~/Library/Application Support/automacao-ponto/ntfy.json`, com
permissão somente para seu usuário. **Não os coloque no GitHub:** no ntfy.sh,
o tópico funciona como uma senha.

Teste o envio:

```bash
python bater_ponto.py --test-notification
```

O teste deve chegar ao iPhone pelo ntfy e também gerar uma notificação local no
Mac. Para o Apple Watch SE (2ª geração), permita notificações do ntfy no iPhone
e ative o espelhamento em **app Watch > Notificações > ntfy**. Como é padrão do
watchOS, alertas normalmente aparecem no relógio quando o iPhone está bloqueado
e o relógio está desbloqueado/no pulso; com o iPhone desbloqueado, aparecem nele.
Se o teste não chegar, confira a assinatura do tópico no app ntfy e as
permissões em **Ajustes > Notificações > ntfy**.

Depois de confirmar o teste, instale o agendamento e o aplicativo clicável na
Mesa:

```bash
python bater_ponto.py --install-agent
```

O comando cria um LaunchAgent do usuário e `Bater ponto.app` na Mesa. O agente
é executado ao iniciar a sessão, em intervalos de 15 minutos e às 17:07. Ao
retomar depois de um intervalo longo, ele verifica o último dia útil; se o campo
estiver zerado, abre uma confirmação antes de lançar 8 horas.

<p align="right"><a href="#readme-top">Voltar ao topo</a></p>

## Uso

- **Agendamento:** de segunda a sexta, tenta lançar 8 horas para hoje às 17:07
  e avisa pelo macOS e pelo ntfy após o resultado.
- **Confirmação do sucesso:** depois de o site mostrar **“Salvo com sucesso!”**,
  o Mac exibe **“✅ Ponto batido”** e o ntfy envia **“Ponto registrado”** ao
  celular, com a tag visual de confirmação `✔️` e a quantidade de horas/data.
- **Recuperação:** ao iniciar ou retomar o Mac, consulta o último dia útil.
  Só pede confirmação se o campo estiver zerado; valores existentes não são
  substituídos nem somados.
- **Falha:** a automação tenta avisar pelo macOS e pelo ntfy. Confira o
  calendário antes de tentar novamente, pois a conexão pode falhar depois de o
  site receber o lançamento.
- **Histórico técnico:** sucessos, valores preservados e erros ficam em
  `~/Library/Application Support/automacao-ponto/logs/activity.log`. O LaunchAgent
  também mantém `launchd-out.log` e `launchd-error.log` nessa pasta.
- **Aplicativo da Mesa:** clique em `Bater ponto.app` para confirmar e tentar
  lançar 8 horas para hoje.
- **Terminal:** para lançar uma data específica até hoje:

  ```bash
  python bater_ponto.py --date 2026-11-19 --hours 8
  ```

O script rejeita datas futuras e horários fora do intervalo permitido. O
agendamento automático não reconhece feriados. Se o Mac estiver desligado ou
sem conexão às 17:07, a primeira execução posterior ao horário tenta lançar o
dia atual. Se ocorrer uma falha, o agente tenta novamente nos próximos ciclos de
15 minutos até concluir; os logs ficam em
`~/Library/Application Support/automacao-ponto/logs/`.

Para remover o agendamento:

```bash
launchctl bootout "gui/$(id -u)/br.com.automacao-ponto"
rm ~/Library/LaunchAgents/br.com.automacao-ponto.plist
```

Depois, envie `Bater ponto.app` da Mesa para o Lixo pelo Finder. Se o projeto
mudar de pasta, remova a instalação anterior e execute `--install-agent`
novamente para atualizar os caminhos.

<p align="right"><a href="#readme-top">Voltar ao topo</a></p>

## Roadmap

- [ ] Validar os seletores com a interface autenticada da Vylex e ajustá-los se
      o site mudar.
- [ ] Considerar suporte a feriados, se houver uma fonte de calendário adequada.
- [ ] Adicionar testes automatizados para os fluxos de navegador sem enviar
      lançamentos reais.

<p align="right"><a href="#readme-top">Voltar ao topo</a></p>

## Contribuindo

Contribuições são bem-vindas. Abra uma issue para discutir uma mudança maior;
para enviar uma alteração:

1. Faça um fork do repositório.
2. Crie uma branch para a mudança.
3. Faça a alteração e execute os testes com `python -m unittest discover -s tests -v`.
4. Abra um pull request descrevendo o comportamento alterado.

Não inclua credenciais, cookies, dados de sessão ou registros reais nos commits
ou nos relatos de bugs.

<p align="right"><a href="#readme-top">Voltar ao topo</a></p>

## Licença

Este projeto ainda não contém um arquivo de licença. Até que uma licença seja
adicionada, não presuma que o código pode ser redistribuído ou reutilizado.

<p align="right"><a href="#readme-top">Voltar ao topo</a></p>

## Contato

Para dúvidas ou sugestões, abra uma issue no repositório onde este projeto for
publicado.

<p align="right"><a href="#readme-top">Voltar ao topo</a></p>

## Agradecimentos

- [Best-README-Template](https://github.com/YagoMilitao/Best-README-Template),
  pela estrutura usada como referência.
- [Documentação do Playwright para Python](https://playwright.dev/python/).
- [Documentação de publicação do ntfy](https://docs.ntfy.sh/publish/).

<p align="right"><a href="#readme-top">Voltar ao topo</a></p>
