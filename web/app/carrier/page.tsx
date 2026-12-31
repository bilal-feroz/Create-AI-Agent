import { Inbox } from "@/components/inbox";
import { Work } from "@/components/participant";
import { Screen } from "@/components/screen";
import { Slots } from "@/components/slots";

export default function Page() {
  return (
    <Screen role="carrier">
      <Work />
      <Slots />
      <Inbox />
    </Screen>
  );
}
