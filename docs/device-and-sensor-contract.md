# Device And Sensor Contract 2.0

Este documento define os devices e entidades criados a partir do
[Payload Contract 2.0](payload-contract.md).

## Devices

A integração cria um device pai para a instância configurada e um device para
cada combinação de `provider` e `account_data.id`.

```text
device_key = <config_entry_id>:<provider>:<account_key>
```

O `account_key` é um hash estável derivado de `provider`, `account_data.id` e
do tipo do ID. Email, username e label não participam da identidade técnica.

O registro interno de providers resolve, sem dados adicionais no payload:

- nome exibido;
- fabricante;
- modelo;
- URL de configuração;
- imagem da entidade de conta.

Para `unknown`, são usados metadados e imagem genéricos quando disponíveis.

## Entidades comuns da conta

Cada device de conta possui as entidades comuns já existentes, incluindo conta,
plano, status, idade da amostra, erro, timestamps, coletor e contador de
requests.

Também possui:

```text
binary_sensor.available
binary_sensor.problem
```

`binary_sensor.available` é derivado de todas as janelas do payload. Ele fica
ligado se pelo menos uma janela tem `limit_reached: false`. Se não houver uma
janela válida ou a coleta falhar, fica desligado.

`binary_sensor.problem` representa erro do provider ou da coleta da conta; não
representa uma janela individual ter atingido o limite.

## Entidades por janela

Para cada item de `usage_data.windows`, a integração cria quatro entidades:

```text
sensor.window_<id>_used_percent
sensor.window_<id>_available_percent
binary_sensor.window_<id>_limit_reached
sensor.window_<id>_reset_at
```

O ID é convertido para um slug seguro para entidade. O `label` é usado no nome
visível; o ID é usado no `unique_id`.

### Percentual usado

```text
native_value = window.used_percent
unit = %
state_class = measurement
```

### Percentual disponível

O coletor não envia este campo. A integração calcula:

```text
native_value = 100 - window.used_percent
unit = %
state_class = measurement
```

### Limite atingido

```text
is_on = window.limit_reached
device_class = problem
```

### Reset

`window.reset_at` vira um sensor com `device_class: timestamp`. Se
`reset_after_seconds` estiver presente, ele pode ser exposto como atributo
diagnóstico; não é necessário criar uma quinta entidade.

## Atualização e persistência

Os sensores devem ser atualizados quando a conta receber novo payload. O
payload bruto não deve ser armazenado nos atributos das entidades.

As chaves das entidades devem usar o ID técnico da janela, nunca o label, a
duração ou o nome apresentado pelo provider. Isso evita que mudança de idioma
ou de nomenclatura quebre dashboards e automações.

## Providers sem janelas

Providers baseados em créditos, sugestões, métricas ou outros conceitos que
não sejam janelas estão fora do escopo deste contrato. Não devem ser forçados a
usar entidades de janela até que um novo contrato seja definido.

## Dados específicos da conexão Codex

A conexão direta da conta Codex mantém as janelas no formato comum e também
expõe `sensor.usage_limit_resets_available`. O estado é a quantidade de resets
guardados disponíveis; o atributo `available` contém título, tipo, descrição,
data de concessão e expiração de cada reset. Esses dados vêm do endpoint de
reset credits do Codex e não fazem parte do payload de webhook.

## Gerenciamento de contas Codex

As ações da integração ficam no cabeçalho da página da integração, ao lado de
**Add entry**. **Connect Codex account** inicia o fluxo guiado de autenticação.
Se o navegador retornar para um endereço local e mostrar erro, copie a URL
completa da barra de endereço e cole-a no formulário do Home Assistant. Essa
URL contém um código temporário de autorização e não deve ser compartilhada.

**Remove connected Codex accounts** apaga as conexões salvas e remove os
estados, entidades e devices Codex correspondentes. A ação continua disponível
quando não há contas; nesse caso, o fluxo informa que não há contas para
remover. Na inicialização, a integração também reconcilia os registros do Home
Assistant com as contas configuradas e limpa registros órfãos deixados por uma
remoção anterior.

**Change webhook ID** abre diretamente a edição do identificador do webhook.
O fluxo de reconfiguração não é usado para conectar ou remover contas Codex.

## What You See In Home Assistant

The integration creates one main device for the webhook and separate devices for
each identified AI account.

### Main Webhook Device

| Entity                            | Type          | What it shows                                                                                                         |
|-----------------------------------|---------------|-----------------------------------------------------------------------------------------------------------------------|
| `sensor.last_ingest_status`       | Sensor        | Result of the last webhook request handled by Home Assistant, such as `ok`, `invalid_json`, or `invalid_contract`.    |
| `binary_sensor.webhook_problem`   | Binary sensor | Turns on when the last webhook request failed validation or ingestion.                                                |
| `sensor.last_webhook_received_at` | Sensor        | When Home Assistant received the latest webhook request.                                                              |
| `sensor.last_source`              | Sensor        | Collector source of the latest valid payload, such as `browser_extension` or `python_collector`. Disabled by default. |
| `sensor.known_accounts`           | Sensor        | Number of AI accounts currently known by the integration.                                                             |
| `sensor.last_unscoped_error`      | Sensor        | Last provider error that could not be tied to a specific account. Disabled by default.                                |

### Account Devices

| Entity                    | Type          | What it shows                                                                                                                                                                                |
|---------------------------|---------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `sensor.account`          | Sensor        | Account label and account metadata, using the best available identifier from the payload.                                                                                                    |
| `sensor.plan`             | Sensor        | Account plan from `account_data.plan.type`, such as `free`, `plus`, or `pro`. This is a normal account sensor, not a diagnostic-only sensor, because it can be useful in dashboards and automations. |
| `sensor.status`           | Sensor        | Provider status for the latest account sample, such as `ok`, `not_authenticated`, `rate_limited`, or `provider_unavailable`.                                                                 |
| `binary_sensor.problem`   | Binary sensor | Turns on when `sensor.status` is not `ok`.                                                                                                                                                   |
| `sensor.last_sample_age`  | Sensor        | Age of the last sample received for that account, in minutes. Helps detect stale data even when the last status was `ok`.                                                                    |
| `sensor.last_error`       | Sensor        | Last provider error code for the account, or `none` when the latest sample has no error. Disabled by default.                                                                                |
| `sensor.collected_at`     | Sensor        | When the external collector read the usage data from the provider. Disabled by default.                                                                                                      |
| `sensor.last_received_at` | Sensor        | When Home Assistant received that account sample. Disabled by default. Enable it to compare with `collected_at` for collector delay, queueing, or stale data.                                |
| `sensor.source`           | Sensor        | Source that produced the account payload. Disabled by default.                                                                                                                               |
| `sensor.request_count`    | Sensor        | Number of accepted samples received for that account. Disabled by default.                                                                                                                   |
| `sensor.usage_limit_resets_available` | Sensor | Direct Codex accounts only: number of stored usage resets available. Its `available` attribute contains reset details, including type and expiry. |

### Account Window Sensors

For each item in `usage_data.windows`, the integration creates:

| Entity pattern | Type | What it shows |
|---|---|---|
| `sensor.window_<id>_used_percent` | Sensor | Percent used in the window. |
| `sensor.window_<id>_available_percent` | Sensor | Percent available, derived by the integration. |
| `binary_sensor.window_<id>_limit_reached` | Binary sensor | Whether that window reached its limit. |
| `sensor.window_<id>_reset_at` | Sensor | Timestamp of the next reset. |
| `binary_sensor.available` | Binary sensor | Whether at least one account window remains available. |

### Status And Limit Signals

| Entity                        | Scope          | Use it for                    | Meaning                                                                                                                                      |
|-------------------------------|----------------|-------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------|
| `sensor.last_ingest_status`   | Webhook        | Collector and webhook health  | Whether Home Assistant accepted the last webhook request. This can fail even when the provider account itself is fine.                       |
| `sensor.status`               | Account        | Provider sample health        | Whether the latest account sample was collected successfully from the provider. `ok` means the payload is valid and provider data is usable. |
| `binary_sensor.problem`       | Account        | Account-level alerts          | Turns on when `sensor.status` is not `ok`. Use this for provider/account errors such as authentication or rate-limit failures.               |
| `binary_sensor.available`     | Account        | Usage availability            | Whether at least one usage window remains available.                                                                                          |
| `binary_sensor.window_*_limit_reached` | Account window | Limit alerts | Whether that specific usage window has reached its limit. |
| `sensor.*_used_percent`       | Account window | Usage dashboards              | How much of a usage window has already been consumed.                                                                                        |
| `sensor.*_available_percent`  | Account window | Remaining capacity dashboards | How much of a usage window is still available.                                                                                               |
Some diagnostic entities are disabled by default to keep new installations
focused on operational sensors. Enable them manually in Home Assistant when you
need collector/source debugging, raw receive timestamps, or request counters.
