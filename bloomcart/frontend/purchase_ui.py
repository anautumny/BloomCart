"""Immediate browser interactions around the server-validated purchase flow."""
import reflex as rx


class PurchaseFlow(rx.Component):
    tag = "BloomPurchaseFlow"
    opened: rx.Var[bool]
    epoch: rx.Var[int]
    revision: rx.Var[int]
    paid: rx.Var[bool]
    on_buy: rx.EventHandler[lambda: []]
    on_closed: rx.EventHandler[lambda epoch: [epoch]]
    on_back: rx.EventHandler[lambda: []]

    def add_imports(self):
        return {"react": ["useEffect", "useReducer", "useRef", "Children"],
                "@radix-ui/themes": ["Dialog"]}

    def add_custom_code(self):
        return [r'''
const bloomPurchaseInitial = {visible: false, stage: "customize", pending: false, error: "", epoch: -1, revision: -1};
function bloomPurchaseReducer(state, event) {
  if (event.type === "OPEN") return {...bloomPurchaseInitial, visible: true, epoch: event.epoch, revision: event.revision};
  if (event.type === "CLOSE") return {...state, visible: false, pending: false, error: ""};
  if (!state.visible || (event.epoch !== undefined && event.epoch !== state.epoch)) return state;
  if (event.type === "BUY") return {...state, stage: "review", pending: true, error: "", revision: event.revision};
  if (event.type === "READY" && state.stage === "review" && event.revision !== state.revision)
    return {...state, pending: false, error: "", revision: event.revision};
  if (event.type === "FAIL" && state.stage === "review") return {...state, pending: false, error: event.message};
  if (event.type === "PAID") return {...state, stage: "receipt", pending: false, error: ""};
  if (event.type === "BACK") return {...state, stage: "customize", pending: false, error: ""};
  return state;
}
function BloomPurchaseFlow({opened, epoch, revision, paid, onBuy, onClosed, onBack, children}) {
  const [state, dispatch] = useReducer(bloomPurchaseReducer, bloomPurchaseInitial);
  const shownEpoch = useRef(-1);
  useEffect(() => {
    if (opened && shownEpoch.current !== epoch) {
      shownEpoch.current = epoch;
      dispatch({type: "OPEN", epoch, revision});
    } else if (!opened) dispatch({type: "CLOSE"});
  }, [opened, epoch]);
  useEffect(() => { dispatch({type: "READY", epoch, revision}); }, [epoch, revision]);
  useEffect(() => { if (paid) dispatch({type: "PAID", epoch}); }, [paid, epoch]);
  useEffect(() => {
    if (!state.pending) return;
    const timer = setTimeout(() => dispatch({type: "FAIL", epoch: state.epoch,
      message: "Checkout hasn't responded yet. You can retry or close this window. No order is placed until you confirm payment."}), 12000);
    return () => clearTimeout(timer);
  }, [state.pending, state.epoch, state.revision]);
  const close = () => {
    dispatch({type: "CLOSE"});
    try { Promise.resolve(onClosed(state.epoch)).catch(() => {}); } catch (_) { /* Local dismissal must always work. */ }
  };
  const buy = () => {
    dispatch({type: "BUY", epoch: state.epoch, revision});
    const failed = () => dispatch({type: "FAIL", epoch: state.epoch, message: "Couldn't connect to checkout. Please retry."});
    try { Promise.resolve(onBuy()).catch(failed); } catch (_) { failed(); }
  };
  const back = () => {
    dispatch({type: "BACK", epoch: state.epoch});
    try { Promise.resolve(onBack()).catch(() => {}); } catch (_) {}
  };
  const action = event => {
    const button = event.target.closest?.("[data-purchase-action]");
    if (!button || button.disabled) return;
    event.preventDefault(); event.stopPropagation();
    if (button.dataset.purchaseAction === "buy") buy();
    else if (button.dataset.purchaseAction === "back") back();
    else if (button.dataset.purchaseAction === "close") close();
  };
  const steps = Children.toArray(children);
  const waiting = state.stage === "review" && (state.pending || state.error);
  return <Dialog.Root open={state.visible} onOpenChange={value => { if (!value) close(); }}>
      <Dialog.Content className={state.stage === "customize" ? "arrangement-dialog" : "direct-purchase-dialog"}
        style={{maxWidth: state.stage === "customize" ? "1040px" : "600px"}} onClickCapture={action}>
        {waiting ? <>
          <div className="customization-header purchase-local-header">
            <div><Dialog.Title className="customization-title">{state.error ? "Checkout needs attention" : "Preparing your order..."}</Dialog.Title>
              <Dialog.Description className="customization-description">Your selected flower goes straight to checkout.</Dialog.Description></div>
            <Dialog.Close asChild><button type="button" className="purchase-local-close">Close</button></Dialog.Close>
          </div>
          <div className="purchase-local-wait" role={state.error ? "alert" : "status"} aria-live="polite">
            {state.error ? <><p>{state.error}</p><button type="button" className="primary-button" onClick={buy}>Try again</button>
              <button type="button" className="purchase-local-back" onClick={back}>Back to customization</button></>
              : <><span className="purchase-local-spinner" aria-hidden="true"/><p>Checking stock and the current price...</p></>}
          </div>
        </> : steps[state.stage === "receipt" ? 2 : state.stage === "review" ? 1 : 0]}
      </Dialog.Content>
    </Dialog.Root>;
}
''']
