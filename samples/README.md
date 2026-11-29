# Sample inputs

Fictional documents for trying the agent pod end to end.

| File | Upload as |
| --- | --- |
| `Sample_BRD_Customer_Account_Overview.docx` | Business Requirements |
| `Sample_SOR_CoreBanking_API.yaml` | SOR API specification |

There is no Demand Form on purpose, so the Delivery Manager has one to write. The BRD leaves a few
things open (partner access, balance caching, token claims) so the agents have real questions to ask.
The SOR uses its own field names and formats (for example `AVAIL_BAL` as a string, dates as
`YYYYMMDD`, oldest-first sorting), so the API Mapping file has real transformations to describe.
