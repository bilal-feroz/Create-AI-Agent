import { Inbox } from "@/components/inbox";
import { MyNeeds, Work } from "@/components/participant";
import { Screen } from "@/components/screen";
import { Columns } from "@/components/ui";

export default function Page() {
  return (
    <Screen role="recipient">
      <Columns side={<Inbox />}>
        <Work />
        <MyNeeds />
      </Columns>
    </Screen>
  );
}
