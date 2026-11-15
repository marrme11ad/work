// Translations for text with numbers or names in it, which a fixed dictionary can't hold.
// Each pattern matches the whole (trimmed) English text; `to` gives the [Russian, Spanish] text for a match.
// `tr` translates a part that is itself in the dictionary (for example a page name inside a tab title).

type Match = RegExpExecArray
type Make = (m: Match, tr: (s: string) => string) => string
export interface Pattern { re: RegExp; to: [Make, Make] }

/** Russian plural: 1 товар, 2 товара, 5 товаров. */
const ru = (n: number, one: string, few: string, many: string) => {
  const a = Math.abs(n) % 100, b = a % 10
  return a > 10 && a < 20 ? many : b === 1 ? one : b >= 2 && b <= 4 ? few : many
}
const num = (s: string) => Number(s.replace(/[^\d.-]/g, ''))

export const PATTERNS: Pattern[] = [
  // Messages from the team
  { re: /^On hand: (.+) → (.+)$/, to: [m => `Остаток: ${m[1]} → ${m[2]}`, m => `Existencias: ${m[1]} → ${m[2]}`] },
  { re: /^The system shows (\d+)\. Leave empty if you only want to describe the problem\.$/, to: [
    m => `В системе сейчас ${m[1]}. Оставьте пустым, если хотите только описать проблему.`,
    m => `El sistema muestra ${m[1]}. Déjalo vacío si solo quieres describir el problema.`] },
  // Browser-tab titles: "Dashboard · Supply Chain AI"
  { re: /^(.+) · (Supply Chain AI)$/, to: [(m, tr) => `${tr(m[1])} · ${m[2]}`, (m, tr) => `${tr(m[1])} · ${m[2]}`] },

  // Dashboard
  { re: /^(\d+) things?$/, to: [m => `${m[1]} ${ru(num(m[1]), 'задача', 'задачи', 'задач')}`, m => `${m[1]} ${num(m[1]) === 1 ? 'tarea' : 'tareas'}`] },
  { re: /^(\d+) things to look at$/, to: [m => `${m[1]} ${ru(num(m[1]), 'задача', 'задачи', 'задач')}`, m => `${m[1]} asuntos que revisar`] },
  { re: /^(\d+) item-locations? (?:is|are) out of stock$/, to: [m => `${m[1]} ${ru(num(m[1]), 'позиция', 'позиции', 'позиций')} без остатка`, m => `${m[1]} artículos sin stock`] },
  { re: /^(\d+) at risk of running out$/, to: [m => `${m[1]} под угрозой нехватки`, m => `${m[1]} en riesgo de agotarse`] },
  { re: /^(\d+) purchase orders? (?:is|are) overdue$/, to: [m => `${m[1]} ${ru(num(m[1]), 'заказ просрочен', 'заказа просрочены', 'заказов просрочены')}`, m => `${m[1]} pedidos vencidos`] },
  { re: /^(\$[\d.,]+[KM]?) of suggested orders$/, to: [m => `${m[1]} в рекомендуемых заказах`, m => `${m[1]} en pedidos sugeridos`] },
  { re: /^Review (\$[\d.,]+[KM]?) of orders$/, to: [m => `Проверить заказы на ${m[1]}`, m => `Revisar ${m[1]} en pedidos`] },
  { re: /^(\d+) out of stock · (\d+) at risk$/, to: [m => `${m[1]} нет в наличии · ${m[2]} под угрозой`, m => `${m[1]} sin stock · ${m[2]} en riesgo`] },
  { re: /^([\d,]+) item-locations$/, to: [m => `${m[1]} позиций`, m => `${m[1]} artículos-ubicación`] },
  { re: /^(\d+) overstocked item-locations$/, to: [m => `${m[1]} позиций с избытком`, m => `${m[1]} con exceso de stock`] },
  { re: /^(.+) · (\d+) overdue$/, to: [m => `${m[1]} · ${m[2]} просрочено`, m => `${m[1]} · ${m[2]} vencidos`] },
  { re: /^([+−-]?\d+)% vs last 30 days$/, to: [m => `${m[1]}% к прошлым 30 дням`, m => `${m[1]}% frente a los últimos 30 días`] },
  { re: /^(News|Weather|Holidays|Exchange rates|Fuel prices) signal · (High|Medium) priority$/, to: [
    (m, tr) => `${tr(m[1])}: сигнал · ${m[2] === 'High' ? 'высокий' : 'средний'} приоритет`,
    (m, tr) => `Señal de ${tr(m[1]).toLowerCase()} · prioridad ${m[2] === 'High' ? 'alta' : 'media'}`] },

  // Tables and lists
  { re: /^(\d+) rows$/, to: [m => `${m[1]} строк`, m => `${m[1]} filas`] },
  { re: /^(\d+) (signals?)$/, to: [m => `${m[1]} ${ru(num(m[1]), 'сигнал', 'сигнала', 'сигналов')}`, m => `${m[1]} señales`] },
  { re: /^(\d+(?:\.\d+)?) d$/, to: [m => `${m[1]} дн.`, m => `${m[1]} d`] },
  { re: /^([+−-]\d+(?:\.\d+)?) d$/, to: [m => `${m[1]} дн.`, m => `${m[1]} d`] },
  { re: /^(\d+) \/ (\d+) d$/, to: [m => `${m[1]} / ${m[2]} дн.`, m => `${m[1]} / ${m[2]} d`] },
  { re: /^([\d.]+) \/ ([\d.]+) d$/, to: [m => `${m[1]} / ${m[2]} дн.`, m => `${m[1]} / ${m[2]} d`] },
  { re: /^\((\d+)d\)$/, to: [m => `(${m[1]} дн.)`, m => `(${m[1]} d)`] },
  { re: /^(\d+)d lead · \$([\d.]+)$/, to: [m => `срок ${m[1]} дн. · $${m[2]}`, m => `plazo ${m[1]} d · $${m[2]}`] },
  { re: /^([\d,]+) units$/, to: [m => `${m[1]} шт.`, m => `${m[1]} uds.`] },
  { re: /^(\d+) (?:day|days)$/, to: [m => `${m[1]} ${ru(num(m[1]), 'день', 'дня', 'дней')}`, m => `${m[1]} ${num(m[1]) === 1 ? 'día' : 'días'}`] },
  { re: /^Sort by (.+)$/, to: [(m, tr) => `Сортировать: ${tr(capital(m[1])).toLowerCase()}`, (m, tr) => `Ordenar por ${tr(capital(m[1])).toLowerCase()}`] },
  // Before the general "Remove …" below, which would otherwise match it first. The address is split at its first @,
  // so there is only one way to match it (\S+@\S+ backtracks in quadratic time).
  { re: /^Remove ([^\s@]+@\S+) from the organization\?$/, to: [m => `Удалить ${m[1]} из организации?`, m => `¿Quitar a ${m[1]} de la organización?`] },
  { re: /^Remove (.+)$/, to: [m => `Убрать ${m[1]}`, m => `Quitar ${m[1]}`] },

  // Import: data checks
  { re: /^Only (\d+) days of sales history$/, to: [m => `Только ${m[1]} ${ru(num(m[1]), 'день', 'дня', 'дней')} истории продаж`, m => `Solo ${m[1]} días de historial de ventas`] },
  { re: /^(\d+) days of sales history$/, to: [m => `${m[1]} ${ru(num(m[1]), 'день', 'дня', 'дней')} истории продаж`, m => `${m[1]} días de historial de ventas`] },
  { re: /^Sales stop (\d+) days ago \(last sale (.+)\)$/, to: [m => `Продажи заканчиваются ${m[1]} дн. назад (последняя ${m[2]})`, m => `Las ventas terminan hace ${m[1]} días (última: ${m[2]})`] },
  { re: /^(\d+) of (\d+) products have no sales$/, to: [m => `У ${m[1]} из ${m[2]} товаров нет продаж`, m => `${m[1]} de ${m[2]} productos no tienen ventas`] },
  { re: /^(\d+) of (\d+) products have no stock level$/, to: [m => `У ${m[1]} из ${m[2]} товаров нет остатка`, m => `${m[1]} de ${m[2]} productos no tienen existencias`] },
  { re: /^(\d+) of (\d+) products have no supplier or cost$/, to: [m => `У ${m[1]} из ${m[2]} товаров нет поставщика или цены`, m => `${m[1]} de ${m[2]} productos no tienen proveedor o coste`] },
  { re: /^(\d+) of (\d+) products have no selling price$/, to: [m => `У ${m[1]} из ${m[2]} товаров нет цены продажи`, m => `${m[1]} de ${m[2]} productos no tienen precio de venta`] },
  { re: /^(\d+) suppliers? got a 14-day lead time to start with$/, to: [m => `${m[1]} ${ru(num(m[1]), 'поставщику', 'поставщикам', 'поставщикам')} назначен срок 14 дней для начала`, m => `${m[1]} proveedores con un plazo inicial de 14 días`] },
  { re: /^(\d+) received purchase orders$/, to: [m => `${m[1]} ${ru(num(m[1]), 'полученный заказ', 'полученных заказа', 'полученных заказов')}`, m => `${m[1]} pedidos recibidos`] },
  { re: /^Your data isn't ready for planning yet:$/, to: [() => 'Данные пока не готовы для планирования:', () => 'Tus datos aún no están listos para planificar:'] },
  // (.*) and trimEnd rather than (.*?)\s*: two repeats in a row that both match spaces backtrack in quadratic time
  { re: /^(.*)There are also (\d+) smaller things to look at below\.$/, to: [
    (m, tr) => `${tr(m[1].trimEnd())} Ниже есть ещё ${m[2]} менее важных пункта.`.trim(),
    (m, tr) => `${tr(m[1].trimEnd())} Abajo hay ${m[2]} cosas menores más que revisar.`.trim()] },
  { re: /^Your data is good enough to plan with\. (\d+) things? would make the plan more accurate, starting with:$/, to: [
    m => `Данных достаточно для планирования. ${m[1]} ${ru(num(m[1]), 'пункт', 'пункта', 'пунктов')} сделают план точнее, начиная с:`,
    m => `Tus datos bastan para planificar. ${m[1]} mejoras harían el plan más preciso, empezando por:`] },
  { re: /^Ready$/, to: [() => 'Готово', () => 'Listo'] },

  // Assistant (built-in answers)
  { re: /^(\d+) item-locations$/, to: [m => `${m[1]} позиций`, m => `${m[1]} artículos-ubicación`] },
  { re: /^are projected to run out within (\d+) days\. (\d+) have nothing on order\.$/, to: [
    m => `закончатся в течение ${m[1]} дн. По ${m[2]} из них ничего не заказано.`,
    m => `se agotarán en ${m[1]} días. ${m[2]} no tienen nada pedido.`] },
  { re: /^Nothing is projected to run out in the next (\d+) days\.$/, to: [m => `В ближайшие ${m[1]} дн. ничего не должно закончиться.`, m => `Nada debería agotarse en los próximos ${m[1]} días.`] },
  { re: /^There are$/, to: [() => 'Всего', () => 'Hay'] },
  { re: /^(\d+) open POs$/, to: [m => `${m[1]} открытых заказов`, m => `${m[1]} pedidos abiertos`] },
  { re: /^(\d+) are overdue$/, to: [m => `${m[1]} просрочены`, m => `${m[1]} vencidos`] },

  // Text built from numbers on the pages
  { re: /^Watching (\d+) locations? and (\d+) supplier countr(?:y|ies)$/, to: [
    m => `Отслеживаем ${m[1]} ${ru(num(m[1]), 'склад', 'склада', 'складов')} и ${m[2]} ${ru(num(m[2]), 'страну', 'страны', 'стран')} поставщиков`,
    m => `Vigilando ${m[1]} ubicaciones y ${m[2]} países de proveedores`] },
  { re: /^([+−-]?\d+)% vs last 30 days \(([\d,. ]+)\)$/, to: [m => `${m[1]}% к прошлым 30 дням (${m[2]})`, m => `${m[1]}% frente a los últimos 30 días (${m[2]})`] },
  { re: /^(\d+)% better than the naive baseline \((.+)\)$/, to: [m => `на ${m[1]}% лучше наивной модели (${m[2]})`, m => `${m[1]}% mejor que el modelo ingenuo (${m[2]})`] },
  { re: /^No better than the naive baseline \((.+)\)$/, to: [m => `Не лучше наивной модели (${m[1]})`, m => `No mejor que el modelo ingenuo (${m[1]})`] },
  { re: /^(\d+) min ago$/, to: [m => `${m[1]} мин назад`, m => `hace ${m[1]} min`] },
  { re: /^(\d+) h ago$/, to: [m => `${m[1]} ч назад`, m => `hace ${m[1]} h`] },
  { re: /^· checks run every (\d+) min$/, to: [m => `· проверки каждые ${m[1]} мин`, m => `· comprobaciones cada ${m[1]} min`] },
  { re: /^\((\d+) problems? last check\)$/, to: [m => `(${m[1]} проблем при последней проверке)`, m => `(${m[1]} problemas en la última comprobación)`] },
  { re: /^(\d+) items need action$/, to: [m => `${m[1]} позиций требуют действий`, m => `${m[1]} artículos requieren acción`] },
  { re: /^Promised ([\d.]+) days$/, to: [m => `Обещано ${m[1]} дн.`, m => `Prometido ${m[1]} días`] },
  { re: /^Real ([\d.]+) days$/, to: [m => `Реально ${m[1]} дн.`, m => `Real ${m[1]} días`] },
  { re: /^Select (.+) to (.+)$/, to: [m => `Выбрать: ${m[1]} → ${m[2]}`, m => `Seleccionar ${m[1]} → ${m[2]}`] },
  { re: /^Billed (.+) every month\.$/, to: [m => `Списывается ${m[1]} каждый месяц.`, m => `Se cobra ${m[1]} cada mes.`] },
  { re: /^Billed (.+) once a year \((.+) less than 12 monthly payments\)\.$/, to: [m => `Списывается ${m[1]} раз в год (на ${m[2]} меньше, чем 12 ежемесячных платежей).`, m => `Se cobra ${m[1]} una vez al año (${m[2]} menos que 12 pagos mensuales).`] },
  { re: /^Only (\d+)% of orders on time$/, to: [m => `Только ${m[1]}% заказов вовремя`, m => `Solo el ${m[1]}% de los pedidos a tiempo`] },

  // Confirmation dialogs with names in them
  { re: /^Cancel PO-(\d+)\?$/, to: [m => `Отменить заказ PO-${m[1]}?`, m => `¿Cancelar el pedido PO-${m[1]}?`] },
  // ("Remove … from the organization?" is under Tables and lists, before the general "Remove …")

  // Signals
  { re: /^Updated (.+)$/, to: [m => `Обновлено: ${m[1]}`, m => `Actualizado: ${m[1]}`] },
  { re: /^Watching (\d+) locations? and (\d+) supplier countr(?:y|ies)$/, to: [
    m => `Отслеживаем ${m[1]} ${ru(num(m[1]), 'склад', 'склада', 'складов')} и ${m[2]} ${ru(num(m[2]), 'страну', 'страны', 'стран')} поставщиков`,
    m => `Vigilando ${m[1]} ubicaciones y ${m[2]} países de proveedores`] },
]

function capital(s: string) { return s.charAt(0).toUpperCase() + s.slice(1) }
