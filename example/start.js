// Starts the example with the service that stands in for a real one.

import { startLamps } from "./lamps.js";
import { openStandIn } from "./stand-in-service.js";

// with a real service: startLamps({ url: "/api" })
startLamps({ url: "/api", createSocket: openStandIn });
