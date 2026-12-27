# ZeroTier GUI

Interface gráfica leve e simples para controlar o **ZeroTier One** no Linux.
Detecta o serviço do ZeroTier, permite iniciá-lo, conectar-se a uma rede pelo
ID, ver as redes conectadas (nome, ID, tipo, endereços IP e status) e
desconectar redes existentes.

[![Release](https://img.shields.io/github/v/release/jonetoo/zerotier-gui)](https://github.com/jonetoo/zerotier-gui/releases/latest)

- Interface em português, com **tema claro/escuro automático** (segue o tema
  do sistema e pode ser alternado manualmente pelo botão **Tema** no cabeçalho).
- Backend baseado nos comandos do sistema:
  - `sudo zerotier-cli join <id>`
  - `sudo zerotier-cli listnetworks` (`-j` quando suportado)
  - `sudo zerotier-cli leave <id>`
  - `systemctl` para detectar/iniciar o serviço `zerotier-one`
- Entregue como **AppImage** (`dist/zerotier-gui-x86_64.AppImage`), contendo
  apenas a interface: o ZeroTier One (`zerotier-cli`/`zerotier-one`) e o
  `systemd`/`sudo` vêm do sistema.

## Requisitos do sistema

Para **executar** o AppImage:

- Linux x86_64 com glibc compatível com a máquina que gerou o pacote (veja
  [Portabilidade](#portabilidade)).
- `zerotier-one` instalado (fornece `zerotier-cli` e o serviço
  `zerotier-one.service`).
- `systemctl` (systemd) e/ou `pgrep` para detectar o serviço.
- `sudo` (com ou sem senha) — veja [Privilégios e segurança](#privilégios-e-segurança).
- FUSE (`libfuse2`/`fuse2`) para montar o AppImage. Sem FUSE, execute com
  `APPIMAGE_EXTRACT_AND_RUN=1 ./zerotier-gui-x86_64.AppImage`.

Para **compilar** a partir do código:

- Python 3.10+ com `python3-venv`/`pip` (no Arch: `python-pip`).
- Acesso à rede na primeira vez (baixa PySide6, PyInstaller e `appimagetool`).
- `curl` ou `wget`.

## Download

Baixe o AppImage mais recente na página de
[releases](https://github.com/jonetoo/zerotier-gui/releases/latest):

```bash
curl -LO https://github.com/jonetoo/zerotier-gui/releases/latest/download/zerotier-gui-x86_64.AppImage
curl -LO https://github.com/jonetoo/zerotier-gui/releases/latest/download/zerotier-gui-x86_64.AppImage.sha256
sha256sum -c zerotier-gui-x86_64.AppImage.sha256
chmod +x zerotier-gui-x86_64.AppImage
./zerotier-gui-x86_64.AppImage
```

## Como usar

```bash
chmod +x dist/zerotier-gui-x86_64.AppImage
./dist/zerotier-gui-x86_64.AppImage
```

Se o serviço estiver parado, a janela mostra um aviso com o botão
**Iniciar serviço**. Após o serviço ficar ativo, informe o ID da rede (16
caracteres hexadecimais, ex.: `8056c2e21c000001`) e clique em **Conectar**.
As redes conectadas aparecem na lista; use **Desconectar** (com confirmação)
para sair de uma rede. O botão **Atualizar** força uma nova consulta e a lista
também é atualizada automaticamente a cada 5 segundos enquanto o serviço está
ativo.

O diálogo de senha de administrador aparece como janela modal filha da janela
principal, centralizado sobre ela (funciona bem em gerenciadores de janelas
tiling, como Hyprland/Sway).

### Tema claro/escuro

No canto superior direito, o botão **Tema** alterna entre **Sistema**, **Claro**
e **Escuro**; a escolha fica salva em
`~/.config/zerotier-gui/settings.ini` (respeitando `XDG_CONFIG_HOME`).

No modo **Sistema**, a detecção acontece em camadas, nesta ordem:

1. `ZEROTIER_GUI_THEME` (se definido: `light`/`claro` ou `dark`/`escuro`);
2. esquema de cores informado pelo Qt/portal (`colorScheme`);
3. `gsettings` do GNOME (`org.gnome.desktop.interface color-scheme`,
   `prefer-dark`/`prefer-light` e `gtk-theme`);
4. variável `GTK_THEME` e arquivos `gtk-3.0/settings.ini`/`gtk-4.0/settings.ini`;
5. paleta padrão do Qt, como último recurso.

O tema é reavaliado quando o sistema muda o esquema (sinal do Qt) e também a
cada 5 segundos enquanto o modo for **Sistema**, então mudanças em
`gsettings`/GTK são aplicadas sem reiniciar o aplicativo — inclusive no diálogo
de senha e nas mensagens de confirmação.

### Opções de linha de comando

- `--version`: imprime a versão (`0.1.0`).
- `--askpass <prompt>`: uso interno pelo `SUDO_ASKPASS` (não é necessário
  chamar manualmente).
- `ZEROTIER_GUI_THEME=light|dark|system`: força o tema no modo **Sistema** e
  tem prioridade sobre a preferência salva.

## Privilégios e segurança

- O ZeroTier exige privilégios para `join`/`leave`/`listnetworks` e para
  iniciar o serviço via `systemctl`. O aplicativo usa `sudo -A` com um
  `SUDO_ASKPASS` próprio, pois nem todo ambiente tem um agente polkit ativo.
- A senha é digitada em um diálogo Qt e entregue ao `sudo` via saída padrão do
  processo auxiliar; **nada é gravado em disco**. O diálogo conversa com o
  aplicativo principal por um socket Unix dentro de `$XDG_RUNTIME_DIR/zerotier-gui`
  (diretório `0700`, socket `0600`).
- Quando o `sudo` do sistema usa cache de credenciais (padrão), as atualizações
  automáticas usam `sudo -n` (sem interação). Se a sessão expirar, a atualização
  automática é pausada e o app pede para clicar em **Atualizar**, que solicita
  a senha novamente.
- Se o usuário já for `root` ou tiver `NOPASSWD` para os comandos, nenhum
  diálogo é exibido.
- O ícone é próprio (genérico de rede), sem uso de logotipos oficiais do
  ZeroTier.

## Estrutura do projeto

```
.
├── .github/workflows/release.yml       # testes + build + release automática em tags v*
├── dist/zerotier-gui-x86_64.AppImage   # pacote gerado (~79 MB, fora do git)
├── scripts/build_appimage.sh           # build completo (venv + PyInstaller + AppImage)
├── packaging/
│   ├── zerotier_gui.spec               # spec do PyInstaller (onedir)
│   ├── launcher.py                     # ponto de entrada do PyInstaller
│   ├── AppRun                          # inicializador do AppImage
│   ├── zerotier-gui.desktop            # atalho freedesktop
│   └── zerotier-gui.metainfo.xml       # metadados AppStream
├── src/zerotier_gui/
│   ├── app.py                          # QApplication, tema e ponto de entrada
│   ├── paths.py                        # localização de recursos (fonte/congelado)
│   ├── core/
│   │   ├── zerotier.py                 # comandos, parseamento e classificação de erros
│   │   ├── preferences.py              # preferência de tema salva em settings.ini
│   │   ├── askpass.py                  # wrapper SUDO_ASKPASS e limpeza
│   │   ├── askpass_server.py           # servidor de socket local do diálogo de senha
│   │   └── askpass_client.py           # cliente do socket (processo --askpass)
│   ├── ui/
│   │   ├── main_window.py              # janela principal e fluxo de operações
│   │   ├── askpass.py                  # diálogo de senha
│   │   └── theme.py                    # paletas, detecção automática e folha de estilo
│   └── resources/                      # icon.svg / icon.png
├── tests/                              # testes unitários e de fluxo da interface
├── requirements.txt                    # PySide6
├── requirements-build.txt              # PyInstaller
└── LICENSE                             # MIT
```

## Desenvolvimento e testes

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -r requirements-build.txt

# Rodar a partir do código-fonte
PYTHONPATH=src .venv/bin/python -m zerotier_gui

# Testes (não tocam no serviço real nem pedem senha)
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -v
```

Os testes cobrem:

- `test_core.py`: montagem dos comandos, parseamento de `listnetworks`
  (JSON/texto), classificação de falhas (autenticação, permissão, serviço,
  rede não encontrada etc.);
- `test_askpass.py`: wrapper `SUDO_ASKPASS`, permissões, limpeza de arquivos
  órfãos e protocolo do socket (senha, cancelamento, cliente desconectado,
  fechamento da janela);
- `test_ui_flow.py`: fluxo completo da interface em modo offscreen com
  `systemctl`, `zerotier-cli` e `sudo` simulados (serviço parado → iniciar →
  conectar → atualização automática → desconectar), além do diálogo de senha
  modal via socket (senha errada, cancelamento e senha correta) e do ciclo do
  botão de tema (Sistema → Claro → Escuro), com persistência e aplicação
  automática das mudanças do sistema;
- `test_theme.py`: leitura/gravação das preferências, prioridade da detecção
  (Qt → `gsettings` → GTK → arquivo → paleta) e aplicação das folhas de estilo
  clara e escura.

## Build do AppImage

```bash
./scripts/build_appimage.sh
```

O script:

1. Cria/reutiliza o ambiente virtual `.venv` e instala `requirements.txt` +
   `requirements-build.txt` (PySide6 e PyInstaller);
2. Compila o executável com PyInstaller em modo `onedir`
   (`packaging/zerotier_gui.spec`);
3. Monta o `AppDir` com `AppRun`, `.desktop`, ícones, metainfo e o executável;
4. Baixa o `appimagetool` contínuo (se não houver `APPIMAGETOOL` no ambiente ou
   em `build/tools`), com `APPIMAGE_EXTRACT_AND_RUN=1` para funcionar sem FUSE;
5. Gera `dist/zerotier-gui-x86_64.AppImage` e verifica `--version`.

Variáveis úteis: `VENV=/caminho/do/venv`, `ARCH=x86_64`,
`APPIMAGETOOL=/caminho/do/appimagetool`.

### Release automática (GitHub Actions)

O workflow [`.github/workflows/release.yml`](.github/workflows/release.yml)
roda a cada tag `v*` (e manualmente em **Actions → Run workflow**): instala as
dependências em Ubuntu 22.04, executa os testes em modo offscreen, compila o
AppImage, gera o `.sha256` e publica os dois arquivos em uma **GitHub Release**.

Para lançar uma nova versão (ex.: `0.1.0` → `0.1.1`), atualize
`src/zerotier_gui/__init__.py`, faça commit e envie a tag:

```bash
git tag -a v0.1.1 -m "ZeroTier GUI 0.1.1"
git push origin v0.1.1
```

## Portabilidade

O executável embutido é vinculado ao **glibc da máquina/ambiente de build**.
O AppImage anexado na release é compilado no Ubuntu 22.04 (glibc 2.35), então
funciona em distribuições com glibc igual ou mais recente (Ubuntu 22.04+,
Debian 12+, Fedora, Arch etc.). Se você gerar o AppImage localmente no Arch
atual, ele fica vinculado à glibc mais nova da sua máquina — nesse caso prefira
o artefato da release ou compile em um ambiente mais antigo (container ou
Ubuntu 22.04).

O AppImage contém apenas a interface (Python, PySide6/Qt e recursos). Não
inclui `zerotier-one`/`zerotier-cli`, `systemd` nem `sudo`.

## Limitações conhecidas

- Suporte a Linux x86_64 (o build pode ser refeito para outra arquitetura com
  `ARCH=...`, desde que as dependências Python estejam disponíveis).
- A detecção do serviço usa `systemctl is-active zerotier-one.service` com
  fallback para `pgrep -x zerotier-one`; iniciar o serviço usa
  `systemctl start zerotier-one.service`.
- `sudo` sem cache de credenciais (por exemplo, `timestamp_timeout=0`) fará a
  atualização automática ser pausada após cada operação; basta clicar em
  **Atualizar** para informar a senha novamente.
- Em ambientes sem portal XDG (ex.: Hyprland sem xdg-desktop-portal), o Qt pode
  registrar um aviso inofensivo `Failed to register with host portal` no
  stderr.

## Licença

MIT — veja [`LICENSE`](LICENSE).
