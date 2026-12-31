import { Inbox } from "@/components/inbox";
import { MyLots, Work } from "@/components/participant";
import { Screen } from "@/components/screen";

export default function Page() {
  return (
    <Screen role="supplier">
      <Work />
      <MyLots />
      <Inbox />
    </Screen>
  );
}
