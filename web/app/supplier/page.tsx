import { Inbox } from "@/components/inbox";
import { MyLots, Work } from "@/components/participant";
import { Screen } from "@/components/screen";
import { Columns } from "@/components/ui";

export default function Page() {
  return (
    <Screen role="supplier">
      <Columns side={<Inbox />}>
        <Work />
        <MyLots />
      </Columns>
    </Screen>
  );
}
