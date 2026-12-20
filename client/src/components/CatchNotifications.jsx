import { useSocketEvent } from "../hooks/useSocketEvent";
import { useToast } from "../hooks/useToast";

/** Prikazuje nove ulove na pracenim lokacijama na svakoj stranici. */
export default function CatchNotifications() {
  const toast = useToast();
  useSocketEvent("catch_created", ({ user, species, location }) => {
    toast.info(`${user.first_name} ${user.last_name} je zabelezio ulov (${species.name}) na lokaciji ${location.name}.`);
  });
  return null;
}
