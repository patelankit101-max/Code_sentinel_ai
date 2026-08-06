var express = require('express');
var app = express();

function getTotal(items) {
  var total = 0;
  for (var i = 0; i < items.length; i++) {
    total = total + items[i].price;
  }
  console.log(total);
  return total;
}

app.get('/status', function (req, res) {
  if (req.query.debug == "true") {
    res.send("debug mode");
  } else {
    res.send("ok");
  }
});

port = 3000;
app.listen(port);
