# Read-path map, Onyx 7a1c248 (MIT backend/onyx only)

Static survey 2026-12-11. backend/ee, web/src/app/ee and .agents were not opened. Spot-checked:
factory.py:18/36/53/63, the four direct build_opensearch_document_index callers, query_backend.py:59-70,
chat_utils.py:285.

Main finding: two factories. `build_opensearch_document_index` (factory.py:18) is called directly by
run_tabular_rechunk.py:356, cc_pair_ids_backfill/tasks.py:128, port_copy.py:250/265/296,
chat_artifact_index.py:97 (delete). A wrapper on `get_default_document_index` misses them; all are
background jobs. With DISABLE_VECTOR_DB, get_default_document_index returns DisabledDocumentIndex.

| id | entry | content read at | source | reaches | via GDDI | note |
|---|---|---|---|---|---|---|
| R1 | POST /admin/search | query_backend.py:59,62,64 (include_hidden=True :70) | index | user | yes | hidden docs included |
| R2 | GET /document/content; MCP resource documents.py:61 | document.py:136,149 | index | user | yes | full text |
| R3 | GET /document/chunk-info | document.py:65/67, route :192 | index | user | yes | |
| R4 | GET /document/document-size-info | document.py:65/67, route :76 | index | user (sizes only) | yes | |
| R5 | POST /search | api.py:199 → search_tool.py:717 → pipeline.py:290 → search_runner.py:66/82; expansion search_utils.py:184,205 | index | both | yes | federated Slack R9 |
| R6 | POST /search/raw; MCP tools/search.py:447/457 | api.py:250 → as R5 | index | user | yes | no LLM |
| R7 | chat send-chat-message (chat_backend.py:984), bots, scheduled, deep research | tool_constructor.py:231/240 | index | both | yes | persisted to SearchDoc.blurb, ToolCall.tool_call_response |
| R8 | open_url tool | tool_constructor.py:346; open_url_tool.py:904 | index | both | yes | |
| R8b | open_url crawl fallback | open_url_tool.py:1001, :1012 | web | both | no | serves URL live if indexed copy dropped |
| R9 | federated Slack | search_tool.py:59; federated_retrieval.py:107 | Slack API | both | no | |
| R10 | postgres_query tool, POST /search/postgres-query (api.py:273) | postgres_tool.py:829; content.py:251,298,386,440; rows content.py:458-476 → postgres_tool.py:460 | index + PG | both | partial | listing/count without content filter reads PG only |
| R11 | sandbox artifact search | artifact_operations.py:1403,1266,1290 | index (artifacts) | LLM | yes | |
| R12 | chat history replay | chat_utils.py:285,303,311,271; process_message.py:1152 | PG | LLM | no | |
| R13 | resume paused run | run_store.py:653,1864 → chat_response.py:1284,1302-1309 | PG | LLM | no | |
| R14 | GET /chat/get-chat-session/{id} (shared too) | chat_backend.py:620,1803,1826; db/chat.py:2850; session_loading.py:501..781; chat_response.py:1399 | PG | user | no | |
| R15 | GET .../agents/{agent_id}/history | chat_backend.py:1985; chat_subagents.py:318-323 | PG | user | no | |
| R16 | GET .../resume-stream | chat_backend.py:2097,2154,2084 | Redis stream buffer | user | no | agent stream :2003 likely same, unopened |
| R17 | Slack button handler | handle_buttons.py:237 (fallback :228-230 no user check) | PG | user | no | |
| R18 | chat/project/persona files into prompt | process_message.py:1186,1213; files.py:324,608,624,646 | file store | LLM | no | same text also indexed |
| R19 | file_reader tool | file_reader_tool.py:116 | file store | LLM | no | |
| R20 | GET /chat/file/{id}, POST preview, GET sessions/{id}/files/{id} | chat_backend.py:1423,1608,1446,1596,1603; access.py:270,328 | file store | user | no | hidden check unconfirmed |
| R21 | titles: hierarchy api.py:91,122; ingestion.py:66,93; administrative.py:61; cc_pair.py:816; persona models.py:379,462 | | PG | user (titles) | no | |
| R22 | suggested questions job | tasks.py:330,343; selection.py:132,135 (ACL None); verification.py:64,142,167; served api.py:31, ranking.py:70,106 | index + PG | LLM, then user | partial | |
| R23 | web search tool and APIs | web_search_tool.py:157; web_search/api.py:164,229,272,288 | web | both | no | not indexed content |
| R24 | inference_sections_from_ids | search_runner.py:167,179,181 | index | none in MIT | n/a | EE callers unsearched |
| R25 | tabular rechunk | run_tabular_rechunk.py:356,152 | raw handle | background | no | |
| R26 | reindex port | port_copy.py:290,296,238; port_reembed.py (contextual RAG LLM) | raw handle | background (LLM) | no | |
| R27 | other raw handles, no content out | cc_pair_ids_backfill:128; index_reclaim:102; pre_swap_warmup:138; tenant_chunks:47,66; new_deployment:67; setup:404; search_settings:602,837 | raw handle | metadata | no | |
| R28 | write/delete-only GDDI sites | chat_artifact_indexing:156; docprocessing:2122; shared:288; user_file_processing:415,505,905,1129; vespa:550; run_targeted_reindex:151; swap_index:179; search_settings:333,806; ingestion:209,244,344; setup:143 | index | none | yes | |

Unsure: R20 hidden handling; R16 agent stream; R7 caller tracing; incognito Redis history (process_message.py:1201);
R22 pool storage; R24 EE callers (off-limits); R21 persona route.
