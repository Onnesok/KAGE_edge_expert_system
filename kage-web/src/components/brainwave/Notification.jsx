import { notification1 } from "@/lib/brainwave/assets";
import { notificationImages } from "@/constants/brainwave";

const Notification = ({ className, title }) => {
  return (
    <div
      className={`${
        className || ""
      } flex items-center gap-5 rounded-2xl border border-n-1/10 bg-n-9/40 p-4 pr-6 backdrop-blur`}
    >
      <img
        src={notification1}
        width={62}
        height={62}
        alt=""
        className="rounded-xl"
      />

      <div className="min-w-0 flex-1">
        <h6 className="mb-1 truncate text-base font-semibold text-n-1">{title}</h6>

        <div className="flex items-center justify-between gap-2">
          <ul className="flex -m-0.5">
            {notificationImages.map((item, i) => (
              <li
                key={i}
                className="flex h-6 w-6 overflow-hidden rounded-full border-2 border-n-12"
              >
                <img src={item} alt="" className="w-full" width={20} height={20} />
              </li>
            ))}
          </ul>
          <div className="body-2 shrink-0 text-n-13">1m ago</div>
        </div>
      </div>
    </div>
  );
};

export default Notification;
