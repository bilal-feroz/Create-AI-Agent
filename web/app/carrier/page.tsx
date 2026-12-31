import { Inbox } from "@/components/inbox";
import { Work } from "@/components/participant";
import { Screen } from "@/components/screen";
import { Slots } from "@/components/slots";
import { Columns } from "@/components/ui";

export default function Page() {
  return (
    <Screen role="carrier">
      <Columns side={<Inbox />}>
        <Work />
        <Slots />
      </Columns>
    </Screen>
  );
}
