# ZeroTier GUI

Interface gráfica leve e simples para gerenciar o **ZeroTier One** no Linux.

Com o ZeroTier GUI, você pode iniciar o serviço do ZeroTier, conectar-se a uma rede pelo ID, visualizar as redes conectadas e desconectar-se quando quiser. A interface está em português e oferece temas claro, escuro e automático.

[![Release](https://img.shields.io/github/v/release/jonetoo/zerotier-gui)](https://github.com/jonetoo/zerotier-gui/releases/latest)

## Imagens

<details>
<summary><strong>Tema claro</strong></summary>

![light theme](image/light.png)

</details>

<details>
<summary><strong>Tema escuro</strong></summary>

![dark theme](image/dark.png)

</details>

## Requisitos

Para utilizar o aplicativo, você precisa de:

- Linux x86_64.
- **ZeroTier One** instalado e configurado no sistema.
- `systemd` e `systemctl` para iniciar o serviço.
- `sudo` para executar operações que exigem privilégios de administrador.
- FUSE (`libfuse2` ou `fuse2`) para executar o AppImage normalmente.

> **Importante:** o AppImage inclui a interface gráfica, mas não inclui o ZeroTier One. Instale o ZeroTier One separadamente antes de utilizar o aplicativo.

## Download

Baixe a versão mais recente em **[releases](https://github.com/jonetoo/zerotier-gui/releases/latest)**

Na página, baixe o arquivo `zerotier-gui-x86_64.AppImage`.

## Instalação e execução

O aplicativo é distribuído no formato AppImage, portanto não precisa de instalação tradicional.

Se for executar via terminal:

1. Abra o terminal na pasta onde o arquivo foi baixado.
2. Dê permissão de execução:

   ```bash
   chmod +x zerotier-gui-x86_64.AppImage
   ```

3. Execute o aplicativo:

   ```bash
   ./zerotier-gui-x86_64.AppImage
   ```

Se aparecer uma mensagem relacionada ao FUSE e o aplicativo não iniciar, tente executar com:

```bash
APPIMAGE_EXTRACT_AND_RUN=1 ./zerotier-gui-x86_64.AppImage
```

## Como utilizar

1. Abra o ZeroTier GUI.
2. Se o serviço do ZeroTier estiver parado, clique em **Iniciar serviço**.
3. Informe o ID da rede à qual deseja se conectar.
4. Clique em **Conectar**.
5. As redes conectadas aparecerão na lista principal.

Para sair de uma rede, clique em **Desconectar** e confirme a operação.

Use **Atualizar** para consultar novamente as redes. A lista também é atualizada automaticamente a cada cinco segundos.

## Senha e permissões

Algumas operações do ZeroTier precisam de privilégios de administrador. Por isso, o sistema pode solicitar sua senha ao iniciar o serviço ou realizar operações de rede.

A senha é solicitada em uma janela do próprio aplicativo e não é armazenada pelo ZeroTier GUI.

Se a senha não for solicitada, isso pode ocorrer porque o sistema já autorizou a operação ou porque sua conta possui permissões administrativas configuradas.

## Solução de problemas

**O aplicativo não abre**

- Confira se o arquivo possui permissão de execução.
- Se houver erro relacionado ao FUSE, tente a execução com `APPIMAGE_EXTRACT_AND_RUN=1`, conforme explicado na seção de instalação.

**O serviço do ZeroTier não inicia**

- Verifique se o ZeroTier One está instalado.
- Confira se sua conta pode executar operações administrativas.
- Se necessário, verifique o estado do serviço `zerotier-one` na sua distribuição Linux.

**Não consigo conectar a uma rede**

- Confira se o ID informado está correto.
- Verifique se o serviço do ZeroTier está ativo.
- Algumas redes exigem autorização do administrador da rede antes de permitir o acesso.

## Compatibilidade e limitações

- Esta versão é destinada a sistemas Linux x86_64.
- O ZeroTier One precisa estar instalado separadamente.
- O funcionamento depende dos serviços e permissões disponíveis no sistema.
- A compatibilidade do AppImage pode variar conforme a distribuição Linux e suas bibliotecas do sistema.

## Licença

Este projeto é distribuído sob a licença **MIT**. Consulte o arquivo [`LICENSE`](LICENSE) para conhecer os termos.
