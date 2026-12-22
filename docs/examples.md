# Examples

Runnable scripts live in [`examples/`](https://github.com/PlayerData/playerdatapy/tree/main/examples).

## Pydantic (typed) — recommended

`PlayerDataAPI` + generated pydantic models. Type-safe field selection, no raw strings.

```python
from playerdatapy.playerdata_api import PlayerDataAPI

api = PlayerDataAPI(client_id="...", client_secret="...")
```

See [`examples/pydantic/quick_start.py`](https://github.com/PlayerData/playerdatapy/blob/main/examples/pydantic/quick_start.py) and the [`example_use.ipynb`](https://github.com/PlayerData/playerdatapy/blob/main/examples/pydantic/example_use.ipynb) notebook for session details, metrics, and raw-data queries.

## Direct GraphQL

Use `gqlclient.Client` directly when you want full control of the query string.

See [`examples/direct/quick_start.py`](https://github.com/PlayerData/playerdatapy/blob/main/examples/direct/quick_start.py).

## Sessions in last 30 days

End-to-end example: authenticate, build a time-windowed query, execute, print results.

```python
import asyncio
import os
from datetime import datetime, timedelta, timezone

import httpx

from playerdatapy.gqlauth import GraphqlAuth, AuthenticationType
from playerdatapy.gqlclient import Client
from playerdatapy.constants import GRAPHQL_URL

CLIENT_ID = os.environ["CLIENT_ID"]
CLIENT_SECRET = os.environ["CLIENT_SECRET"]
CLUB_ID = os.environ["CLUB_ID"]

auth = GraphqlAuth(
    client_id=CLIENT_ID,
    client_secret=CLIENT_SECRET,
    type=AuthenticationType.CLIENT_CREDENTIALS_FLOW,
)

end = datetime.now(timezone.utc)
start = end - timedelta(days=30)

query = """
query Sessions($clubIdEq: ID!, $startTimeGteq: ISO8601DateTime, $endTimeLteq: ISO8601DateTime) {
  sessions(filter: {
    clubIdEq: $clubIdEq,
    startTimeGteq: $startTimeGteq,
    endTimeLteq: $endTimeLteq
  }) {
    id
    startTime
    sessionParticipations {
      ... on TrainingSessionParticipation {
        athleteMetricSet {
          totalDistanceM
          maxSpeedKph
        }
      }
    }
  }
}
"""

variables = {
    "clubIdEq": CLUB_ID,
    "startTimeGteq": start.isoformat(),
    "endTimeLteq": end.isoformat(),
}


async def main():
    client = Client(
        url=GRAPHQL_URL,
        http_client=httpx.AsyncClient(auth=auth.httpx_auth),
    )
    response = await client.execute(query=query, variables=variables)
    sessions = client.get_data(response)["sessions"]
    for s in sessions:
        print(s["id"], s["startTime"])


asyncio.run(main())
```

For the typed/pydantic equivalent, see [`examples/pydantic/quick_start.py`](https://github.com/PlayerData/playerdatapy/blob/main/examples/pydantic/quick_start.py).

## Create a session and attach data

Writing data takes two mutations: `createSession` creates the session record, then `upsertDataRecordings` attaches each athlete's data recording to it.

!!! warning "Mutations write real data"
    Mutations run against whichever environment you point at. Try them against a preview or staging environment first (see [Pointing at a different environment](auth.md#pointing-at-a-different-environment)). The IDs below (`CLUB_ID`, `ATHLETE_ID`, `EDGE_ID`) are placeholders for your own.

### 1. Authenticate with the authorisation code flow

Client credentials are read-only and cannot run mutations, so use an authorisation code flow. The signed-in user must also be staff on the club. See [Authentication](auth.md#choosing-a-grant-type) for the flows and how to choose between them.

```python
from playerdatapy.gqlauth import AuthenticationType
from playerdatapy.playerdata_api import PlayerDataAPI

api = PlayerDataAPI(
    client_id="...",
    authentication_type=AuthenticationType.AUTHORISATION_CODE_FLOW_PCKE,
)
```

### 2. Create the session (typed client)

`Mutation.create_session()` takes a `MutateSessionAttributes`. A training session needs at least a club, a session type, and start and end times. Add `athlete_ids` to list the participating athletes.

```python
import asyncio
from datetime import datetime, timezone

from playerdatapy.custom_fields import (
    CreateSessionPayloadFields,
    SessionInterface,
    ValidationErrorFields,
)
from playerdatapy.custom_mutations import Mutation
from playerdatapy.enums import SessionTypeEnum
from playerdatapy.input_types import MutateSessionAttributes

create_session = Mutation.create_session(
    MutateSessionAttributes(
        clubId="CLUB_ID",
        sessionType=SessionTypeEnum.TrainingSession,
        startTime=datetime(2026, 1, 10, 10, 0, tzinfo=timezone.utc).isoformat(),
        endTime=datetime(2026, 1, 10, 11, 0, tzinfo=timezone.utc).isoformat(),
        athleteIds=["ATHLETE_ID"],
    )
).fields(
    CreateSessionPayloadFields.session().fields(
        SessionInterface.id,
        SessionInterface.start_time,
    ),
    CreateSessionPayloadFields.errors().fields(ValidationErrorFields.full_messages),
)


async def main():
    result = await api.run_mutations("CreateSession", create_session)
    payload = result["createSession"]
    if payload["errors"]:
        raise RuntimeError(payload["errors"])
    session_id = payload["session"]["id"]
    print("Created session", session_id)


asyncio.run(main())
```

Use `SessionTypeEnum.MatchSession` for a match. Dates are ISO 8601 strings. Other optional inputs, such as `description` and `opponent`, are listed in the [schema reference](schema/index.md).

### 3. Attach data with `upsertDataRecordings`

`upsertDataRecordings` is on the typed client too, through `Mutation.upsert_data_recordings()`. It takes the session ID and a list of `UpsertDataRecordingsAttributes`, one per recording. Each needs an `athleteId`. `edgeId` is optional and links the recording to an EDGE device.

```python
from playerdatapy.custom_fields import (
    AthleteFields,
    DataRecordingFields,
    EdgeFields,
    UpsertDataRecordingsPayloadFields,
    ValidationErrorFields,
)
from playerdatapy.custom_mutations import Mutation
from playerdatapy.input_types import UpsertDataRecordingsAttributes

upsert_recordings = Mutation.upsert_data_recordings(
    session_id=session_id,
    attributes=[
        UpsertDataRecordingsAttributes(athleteId="ATHLETE_ID", edgeId="EDGE_ID"),
    ],
).fields(
    UpsertDataRecordingsPayloadFields.data_recordings().fields(
        DataRecordingFields.athlete().fields(AthleteFields.id),
        DataRecordingFields.edge().fields(EdgeFields.id),
    ),
    UpsertDataRecordingsPayloadFields.errors().fields(ValidationErrorFields.full_messages),
)

result = await api.run_mutations("UpsertDataRecordings", upsert_recordings)
payload = result["upsertDataRecordings"]
```

Afterwards, check that `payload["errors"]` is empty and that `payload["dataRecordings"]` has one entry for each athlete you sent. The mutation is an upsert, so sending the same athlete again updates the recording rather than adding a second one.

### 4. Direct GraphQL equivalent

The same two calls with `gqlclient.Client` and raw query strings:

```python
import asyncio

import httpx

from playerdatapy.constants import GRAPHQL_URL
from playerdatapy.gqlauth import AuthenticationType, GraphqlAuth
from playerdatapy.gqlclient import Client

CREATE_SESSION = """
mutation CreateSession($attributes: MutateSessionAttributes!) {
  createSession(attributes: $attributes) {
    session { id startTime }
    errors { fullMessages }
  }
}
"""

UPSERT_DATA_RECORDINGS = """
mutation UpsertDataRecordings(
  $sessionId: ID!
  $attributes: [UpsertDataRecordingsAttributes!]!
) {
  upsertDataRecordings(sessionId: $sessionId, attributes: $attributes) {
    dataRecordings { athlete { id } edge { id } }
    errors { fullMessages }
  }
}
"""

auth = GraphqlAuth(
    client_id="...",
    type=AuthenticationType.AUTHORISATION_CODE_FLOW_PCKE,
)


async def main():
    client = Client(
        url=GRAPHQL_URL,
        http_client=httpx.AsyncClient(auth=auth.httpx_auth),
    )

    response = await client.execute(
        query=CREATE_SESSION,
        variables={
            "attributes": {
                "clubId": "CLUB_ID",
                "sessionType": "TrainingSession",
                "startTime": "2026-01-10T10:00:00Z",
                "endTime": "2026-01-10T11:00:00Z",
                "athleteIds": ["ATHLETE_ID"],
            }
        },
    )
    payload = client.get_data(response)["createSession"]
    session_id = payload["session"]["id"]

    response = await client.execute(
        query=UPSERT_DATA_RECORDINGS,
        variables={
            "sessionId": session_id,
            "attributes": [{"athleteId": "ATHLETE_ID", "edgeId": "EDGE_ID"}],
        },
    )
    print(client.get_data(response)["upsertDataRecordings"])


asyncio.run(main())
```

### 5. Common errors

| Symptom | Cause | Fix |
|---------|-------|-----|
| Empty `500` response on the mutation | The token came from the client credentials flow, which cannot write | Switch to an [authorisation code flow](auth.md#choosing-a-grant-type) |
| `errors[].extensions.permissionError: true` | The signed-in user is not staff on the club | See [Permissions](auth.md#permissions) |
| `400 Bad Request` naming a variable or input field | The query or variables don't match the schema, for example a misspelt input name | Check names against the [schema reference](schema/index.md). See [Errors](errors.md) |
| `createSession` returns `session: null` with entries in `errors` | A validation failure, for example a missing club or time | Read `errors[].fullMessages`, fix the input and resend |

A failed mutation can return `200 OK` with the details in the `errors` array, so check it every time. More in [Errors](errors.md) and the [FAQ](faq.md#can-i-write-or-update-data-mutate-via-the-api).
